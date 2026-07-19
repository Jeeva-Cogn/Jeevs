"""Multi-user and multi-tenant model — organizations, teams, and isolation.

Composes the frozen persistence KV and the Phase-6 RBAC into an
organization/team/membership model with **tenant isolation**: every tenant's
durable data lives under a namespace derived from its organization id, so one
tenant can never read another's storage through this API. Roles map to RBAC
principals; usage limits compose the frozen quota enforcer. This adds a data
model and isolation discipline — it does not replace the security layer.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from jeevs.persistence import KeyValueStore

_ORG_NS = "tenancy.organizations"
_TEAM_NS = "tenancy.teams"
_MEMBER_NS = "tenancy.members"
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")

# Organization roles, ordered least → most privileged.
ROLES = ("member", "admin", "owner")


class TenancyError(ValueError):
    """Invalid tenancy operation (bad id, unknown org, isolation violation)."""


@dataclass(frozen=True, slots=True)
class Organization:
    org_id: str
    name: str
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def as_dict(self) -> dict[str, Any]:
        return {"org_id": self.org_id, "name": self.name,
                "created_at": self.created_at}


@dataclass(frozen=True, slots=True)
class Team:
    team_id: str
    org_id: str
    name: str

    def as_dict(self) -> dict[str, Any]:
        return {"team_id": self.team_id, "org_id": self.org_id,
                "name": self.name}


@dataclass(frozen=True, slots=True)
class Membership:
    org_id: str
    user_id: str
    role: str

    def as_dict(self) -> dict[str, Any]:
        return {"org_id": self.org_id, "user_id": self.user_id,
                "role": self.role}


def tenant_namespace(org_id: str, namespace: str) -> str:
    """The isolated KV namespace for ``namespace`` within a tenant.

    All of a tenant's data is stored under a prefix derived from its org id, so
    two tenants using the same logical namespace never collide."""
    if not _ID_RE.match(org_id):
        raise TenancyError(f"invalid org id {org_id!r}")
    return f"tenant.{org_id}.{namespace}"


class TenancyRegistry:
    """Organizations, teams, and memberships over the durable KV store."""

    def __init__(self, kv: KeyValueStore) -> None:
        self._kv = kv

    # -- organizations ---------------------------------------------------------

    async def create_organization(self, name: str, *, org_id: str = ""
                                  ) -> Organization:
        oid = org_id or uuid.uuid4().hex[:16]
        if not _ID_RE.match(oid):
            raise TenancyError(f"invalid org id {oid!r}")
        if await self._kv.get(_ORG_NS, oid) is not None:
            raise TenancyError(f"organization {oid!r} already exists")
        org = Organization(org_id=oid, name=name)
        await self._kv.put(_ORG_NS, oid, org.as_dict())
        return org

    async def organization(self, org_id: str) -> Organization | None:
        doc = await self._kv.get(_ORG_NS, org_id)
        return Organization(**doc) if doc else None

    async def organizations(self) -> list[Organization]:
        out = []
        for key in await self._kv.keys(_ORG_NS):
            doc = await self._kv.get(_ORG_NS, key)
            if doc:
                out.append(Organization(**doc))
        return out

    async def _require_org(self, org_id: str) -> None:
        if await self.organization(org_id) is None:
            raise TenancyError(f"unknown organization {org_id!r}")

    # -- teams -----------------------------------------------------------------

    async def add_team(self, org_id: str, name: str, *, team_id: str = ""
                       ) -> Team:
        await self._require_org(org_id)
        tid = team_id or uuid.uuid4().hex[:16]
        team = Team(team_id=tid, org_id=org_id, name=name)
        await self._kv.put(_TEAM_NS, f"{org_id}.{tid}", team.as_dict())
        return team

    async def teams(self, org_id: str) -> list[Team]:
        out = []
        for key in await self._kv.keys(_TEAM_NS):
            if not key.startswith(f"{org_id}."):
                continue
            doc = await self._kv.get(_TEAM_NS, key)
            if doc:
                out.append(Team(**doc))
        return out

    # -- membership ------------------------------------------------------------

    async def add_member(self, org_id: str, user_id: str, *,
                         role: str = "member") -> Membership:
        await self._require_org(org_id)
        if role not in ROLES:
            raise TenancyError(f"unknown role {role!r} (roles: {ROLES})")
        member = Membership(org_id=org_id, user_id=user_id, role=role)
        await self._kv.put(_MEMBER_NS, f"{org_id}.{user_id}", member.as_dict())
        return member

    async def remove_member(self, org_id: str, user_id: str) -> bool:
        return await self._kv.delete(_MEMBER_NS, f"{org_id}.{user_id}")

    async def members(self, org_id: str) -> list[Membership]:
        out = []
        for key in await self._kv.keys(_MEMBER_NS):
            if not key.startswith(f"{org_id}."):
                continue
            doc = await self._kv.get(_MEMBER_NS, key)
            if doc:
                out.append(Membership(**doc))
        return out

    async def role_of(self, org_id: str, user_id: str) -> str | None:
        doc = await self._kv.get(_MEMBER_NS, f"{org_id}.{user_id}")
        return doc["role"] if doc else None

    async def is_member(self, org_id: str, user_id: str) -> bool:
        return await self.role_of(org_id, user_id) is not None

    async def has_at_least(self, org_id: str, user_id: str, role: str) -> bool:
        """Role hierarchy check: member ≤ admin ≤ owner."""
        current = await self.role_of(org_id, user_id)
        if current is None or role not in ROLES:
            return False
        return ROLES.index(current) >= ROLES.index(role)

    def grant_rbac(self, roles: Any, org_id: str, user_id: str) -> None:
        """Bind a membership to the frozen RBAC: assign an org-scoped role.

        The RBAC principal is ``org_id:user_id`` so permissions are naturally
        tenant-scoped; the role name is the org role. Composes RoleRegistry."""
        roles.assign(f"{org_id}:{user_id}", f"org:{org_id}")
