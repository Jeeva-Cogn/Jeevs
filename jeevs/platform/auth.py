"""Identity & authentication — API keys, permissions, and the audit log.

Design rules, per the security standards:

- **Keys are never stored.** A key is ``jvs_<key_id>_<secret>`` where the
  secret is 32 bytes of urlsafe randomness; the store holds only the
  SHA-256 digest of the secret. Hashing a high-entropy random token with
  a fast hash is correct (there is nothing to brute-force offline);
  comparison is constant-time. The plaintext is shown exactly once, at
  issuance.
- **Permissions are scopes**, checked per endpoint: ``read`` (inspection),
  ``execute`` (submitting directives, resolving escalations), ``manage``
  (projects, settings, secrets), ``admin`` (key management, audit access
  — implies everything).
- **Every authenticated mutation is audited**: actor, action, resource,
  outcome, timestamp — append-only records in the persistence layer.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets as _secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from jeevs.persistence import KeyValueStore

SCOPES: tuple[str, ...] = ("read", "execute", "manage", "admin")
_PREFIX = "jvs"
_KEYS_NS = "auth-keys"
_AUDIT_NS = "audit"


class AuthError(PermissionError):
    """Missing, malformed, revoked, or under-scoped credentials."""


@dataclass(frozen=True, slots=True)
class Identity:
    key_id: str
    name: str
    scopes: tuple[str, ...]

    def allows(self, scope: str) -> bool:
        return "admin" in self.scopes or scope in self.scopes


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


class ApiKeyService:
    def __init__(self, kv: KeyValueStore) -> None:
        self._kv = kv

    async def issue(self, name: str, scopes: tuple[str, ...]) -> tuple[str, str]:
        """Create a key; returns ``(key_id, plaintext_token)`` — the only

        time the plaintext exists."""
        invalid = set(scopes) - set(SCOPES)
        if invalid or not scopes:
            raise AuthError(f"invalid scopes {sorted(invalid)}; "
                            f"valid: {', '.join(SCOPES)}")
        key_id = uuid.uuid4().hex[:12]
        secret = _secrets.token_urlsafe(32)
        await self._kv.put(_KEYS_NS, key_id, {
            "name": name,
            "scopes": list(scopes),
            "secret_sha256": _digest(secret),
            "created_at": datetime.now(UTC).isoformat(),
            "revoked": False,
        })
        return key_id, f"{_PREFIX}_{key_id}_{secret}"

    async def verify(self, token: str) -> Identity:
        parts = token.split("_", 2)
        if len(parts) != 3 or parts[0] != _PREFIX:
            raise AuthError("malformed API key")
        _, key_id, secret = parts
        record = await self._kv.get(_KEYS_NS, key_id) if key_id.isalnum() else None
        if record is None or record.get("revoked"):
            raise AuthError("unknown or revoked API key")
        if not hmac.compare_digest(record["secret_sha256"], _digest(secret)):
            raise AuthError("invalid API key")
        return Identity(key_id=key_id, name=record["name"],
                        scopes=tuple(record["scopes"]))

    async def revoke(self, key_id: str) -> bool:
        record = await self._kv.get(_KEYS_NS, key_id)
        if record is None:
            return False
        record["revoked"] = True
        await self._kv.put(_KEYS_NS, key_id, record)
        return True

    async def list_keys(self) -> list[dict[str, object]]:
        """Metadata only — digests never leave the store."""
        keys = []
        for key_id in await self._kv.keys(_KEYS_NS):
            record = await self._kv.get(_KEYS_NS, key_id)
            if record is None:
                continue
            keys.append({
                "key_id": key_id,
                "name": record["name"],
                "scopes": record["scopes"],
                "created_at": record["created_at"],
                "revoked": record["revoked"],
            })
        return keys

    async def any_keys(self) -> bool:
        return bool(await self._kv.keys(_KEYS_NS))


class AuditLog:
    """Append-only; keys sort chronologically (timestamp + random suffix)."""

    def __init__(self, kv: KeyValueStore) -> None:
        self._kv = kv

    async def record(self, *, actor: str, action: str, resource: str,
                     outcome: str, detail: str = "") -> None:
        stamp = datetime.now(UTC)
        key = f"{stamp.strftime('%Y%m%dt%H%M%S.%f')}-{uuid.uuid4().hex[:8]}"
        await self._kv.put(_AUDIT_NS, key, {
            "at": stamp.isoformat(),
            "actor": actor,
            "action": action,
            "resource": resource,
            "outcome": outcome,
            "detail": detail,
        })

    async def entries(self, *, limit: int = 100) -> list[dict[str, object]]:
        keys = await self._kv.keys(_AUDIT_NS)
        rows = []
        for key in keys[-limit:]:
            record = await self._kv.get(_AUDIT_NS, key)
            if record is not None:
                rows.append(record)
        return rows
