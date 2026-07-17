"""Service identities and signed requests.

A service identity is a non-human principal (a worker, a coordinator, an
integration) that authenticates by signing its requests rather than
presenting a bearer token. The registry issues an Ed25519 keypair per
identity, stores the public key and the identity's roles, and hands back the
private key exactly once. A signed request binds the method, path, body hash,
timestamp, and a nonce, so verification rejects tampering and replay (a
signature is valid only within a freshness window).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from jeevs.persistence import KeyValueStore
from jeevs.security.crypto import (
    generate_ed25519_keypair,
    sha256_hex,
    sign_bytes,
    verify_bytes,
)

_IDENTITY_NS = "service-identities"


class IdentityError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ServiceIdentity:
    identity_id: str
    name: str
    public_key: str
    roles: tuple[str, ...]
    created_at: str
    revoked: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "identity_id": self.identity_id, "name": self.name,
            "public_key": self.public_key, "roles": list(self.roles),
            "created_at": self.created_at, "revoked": self.revoked,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ServiceIdentity:
        return cls(
            identity_id=data["identity_id"], name=data["name"],
            public_key=data["public_key"], roles=tuple(data["roles"]),
            created_at=data["created_at"], revoked=data["revoked"])


def canonical_request(method: str, path: str, body: bytes,
                      timestamp: str, nonce: str) -> bytes:
    """The exact bytes a request signature covers."""
    return "\n".join([
        method.upper(), path, sha256_hex(body), timestamp, nonce,
    ]).encode()


def sign_request(private_hex: str, *, method: str, path: str, body: bytes,
                 timestamp: str | None = None, nonce: str | None = None
                 ) -> dict[str, str]:
    """Produce the signature headers for a request."""
    ts = timestamp or datetime.now(UTC).isoformat()
    nc = nonce or uuid.uuid4().hex
    signature = sign_bytes(private_hex,
                           canonical_request(method, path, body, ts, nc))
    return {"timestamp": ts, "nonce": nc, "signature": signature}


class IdentityRegistry:
    def __init__(self, kv: KeyValueStore, *,
                 max_skew_seconds: float = 300.0) -> None:
        self._kv = kv
        self._max_skew = max_skew_seconds

    async def issue(self, name: str, roles: tuple[str, ...]
                   ) -> tuple[ServiceIdentity, str]:
        """Create an identity; returns ``(identity, private_key_hex)`` — the

        private key is shown once and never stored."""
        private_hex, public_hex = generate_ed25519_keypair()
        identity = ServiceIdentity(
            identity_id=uuid.uuid4().hex[:16], name=name, public_key=public_hex,
            roles=roles, created_at=datetime.now(UTC).isoformat())
        await self._kv.put(_IDENTITY_NS, identity.identity_id, identity.as_dict())
        return identity, private_hex

    async def get(self, identity_id: str) -> ServiceIdentity | None:
        doc = await self._kv.get(_IDENTITY_NS, identity_id)
        return ServiceIdentity.from_dict(doc) if doc else None

    async def revoke(self, identity_id: str) -> bool:
        identity = await self.get(identity_id)
        if identity is None:
            return False
        await self._kv.put(_IDENTITY_NS, identity_id,
                           {**identity.as_dict(), "revoked": True})
        return True

    async def verify_request(self, identity_id: str, *, method: str, path: str,
                             body: bytes, timestamp: str, nonce: str,
                             signature: str, now: datetime | None = None
                             ) -> ServiceIdentity:
        """Authenticate a signed request; returns the identity or raises.

        Rejects unknown/revoked identities, bad signatures, and stale
        timestamps (replay protection)."""
        identity = await self.get(identity_id)
        if identity is None:
            raise IdentityError(f"unknown identity {identity_id!r}")
        if identity.revoked:
            raise IdentityError(f"identity {identity_id!r} is revoked")
        moment = now or datetime.now(UTC)
        skew = abs((moment - _parse(timestamp)).total_seconds())
        if skew > self._max_skew:
            raise IdentityError(
                f"request timestamp is stale ({skew:.0f}s > {self._max_skew:.0f}s)")
        data = canonical_request(method, path, body, timestamp, nonce)
        if not verify_bytes(identity.public_key, data, signature):
            raise IdentityError("request signature does not verify")
        return identity


def _parse(iso: str) -> datetime:
    dt = datetime.fromisoformat(iso)
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
