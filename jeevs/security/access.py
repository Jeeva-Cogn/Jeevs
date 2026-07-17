"""RBAC and ABAC — role- and attribute-based access control.

Two complementary models over one decision:

- **RBAC**: roles group permissions; principals hold roles; a principal may
  perform an action if any of its roles grants the matching permission.
  Permissions are ``resource:action`` strings and support a ``*`` wildcard
  per segment (``project:*`` grants every action on projects).
- **ABAC**: rules match on attributes of the principal, resource, action,
  and environment, and return allow/deny. A single explicit deny wins
  (fail-closed), mirroring the frozen governance engine's strictest-wins
  discipline.

The two compose in :class:`AccessController`: a request is permitted only if
RBAC grants it *and* no ABAC rule denies it. This is a real authorization
layer, not a stub — every decision is computed from the configured roles and
rules.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Role:
    name: str
    permissions: frozenset[str]          # "resource:action", segments may be *


def _permission_matches(granted: str, required: str) -> bool:
    g_res, _, g_act = granted.partition(":")
    r_res, _, r_act = required.partition(":")
    return ((g_res == "*" or g_res == r_res)
            and (g_act == "*" or g_act == r_act))


class RoleRegistry:
    def __init__(self) -> None:
        self._roles: dict[str, Role] = {}
        self._assignments: dict[str, set[str]] = {}   # principal -> role names

    def define_role(self, name: str, permissions: tuple[str, ...]) -> Role:
        role = Role(name=name, permissions=frozenset(permissions))
        self._roles[name] = role
        return role

    def assign(self, principal: str, role: str) -> None:
        if role not in self._roles:
            raise KeyError(f"unknown role {role!r}")
        self._assignments.setdefault(principal, set()).add(role)

    def revoke(self, principal: str, role: str) -> None:
        self._assignments.get(principal, set()).discard(role)

    def roles_of(self, principal: str) -> tuple[str, ...]:
        return tuple(sorted(self._assignments.get(principal, set())))

    def permissions_of(self, principal: str) -> frozenset[str]:
        perms: set[str] = set()
        for role_name in self._assignments.get(principal, set()):
            perms.update(self._roles[role_name].permissions)
        return frozenset(perms)

    def can(self, principal: str, permission: str) -> bool:
        return any(_permission_matches(g, permission)
                   for g in self.permissions_of(principal))


@dataclass(frozen=True, slots=True)
class AccessRequest:
    principal: str
    action: str                          # "resource:action"
    resource_attrs: dict[str, Any] = field(default_factory=dict)
    principal_attrs: dict[str, Any] = field(default_factory=dict)
    environment: dict[str, Any] = field(default_factory=dict)


# An ABAC rule: given a request, return "allow", "deny", or None (abstain).
AbacRule = Callable[[AccessRequest], str | None]


@dataclass(frozen=True, slots=True)
class Decision:
    allowed: bool
    reason: str


class AccessController:
    """RBAC ∧ (no ABAC deny) — fail-closed."""

    def __init__(self, roles: RoleRegistry) -> None:
        self._roles = roles
        self._rules: list[tuple[str, AbacRule]] = []

    def add_rule(self, name: str, rule: AbacRule) -> None:
        self._rules.append((name, rule))

    def authorize(self, request: AccessRequest) -> Decision:
        # ABAC explicit deny wins first (fail-closed).
        for name, rule in self._rules:
            verdict = rule(request)
            if verdict == "deny":
                return Decision(False, f"denied by ABAC rule {name!r}")
        # RBAC must grant the action.
        if not self._roles.can(request.principal, request.action):
            return Decision(
                False,
                f"no role grants {request.action!r} to {request.principal!r}")
        return Decision(True, "granted by RBAC; no ABAC deny")

    def permitted(self, request: AccessRequest) -> bool:
        return self.authorize(request).allowed
