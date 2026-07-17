"""Tamper-evident audit log — a hash chain over the frozen KV layer.

The Phase 4 audit log records who did what; this makes it *tamper-evident*.
Each entry carries the hash of the previous entry, and its own hash is
``sha256(prev_hash + canonical_entry)``. Any modification, insertion, or
deletion breaks the chain from that point on, and :meth:`verify_integrity`
detects exactly where. This composes the audit concept with the shared
crypto primitives; it does not replace the frozen ``AuditLog`` (which stays
as the platform's application audit) — it is the integrity-guaranteed
variant for security-sensitive trails.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from jeevs.persistence import KeyValueStore
from jeevs.security.crypto import sha256_hex

_AUDIT_NS = "secure-audit"
_META_NS = "secure-audit-meta"
_GENESIS = "0" * 64


@dataclass(frozen=True, slots=True)
class AuditEntry:
    sequence: int
    actor: str
    action: str
    resource: str
    outcome: str
    detail: str
    at: str
    prev_hash: str
    entry_hash: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "sequence": self.sequence, "actor": self.actor,
            "action": self.action, "resource": self.resource,
            "outcome": self.outcome, "detail": self.detail, "at": self.at,
            "prev_hash": self.prev_hash, "entry_hash": self.entry_hash,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AuditEntry:
        return cls(**data)


def _entry_hash(sequence: int, actor: str, action: str, resource: str,
                outcome: str, detail: str, at: str, prev_hash: str) -> str:
    body = json.dumps({
        "sequence": sequence, "actor": actor, "action": action,
        "resource": resource, "outcome": outcome, "detail": detail, "at": at,
        "prev_hash": prev_hash,
    }, sort_keys=True, separators=(",", ":"))
    return sha256_hex(body.encode())


class SecureAuditLog:
    def __init__(self, kv: KeyValueStore) -> None:
        self._kv = kv
        self._sequence = 0
        self._head_hash = _GENESIS
        self._loaded = False

    async def _ensure(self) -> None:
        if self._loaded:
            return
        meta = await self._kv.get(_META_NS, "head")
        if meta:
            self._sequence = meta["sequence"]
            self._head_hash = meta["hash"]
        self._loaded = True

    async def record(self, *, actor: str, action: str, resource: str,
                     outcome: str, detail: str = "",
                     now: datetime | None = None) -> AuditEntry:
        await self._ensure()
        sequence = self._sequence + 1
        at = (now or datetime.now(UTC)).isoformat()
        prev = self._head_hash
        entry_hash = _entry_hash(sequence, actor, action, resource, outcome,
                                 detail, at, prev)
        entry = AuditEntry(sequence=sequence, actor=actor, action=action,
                           resource=resource, outcome=outcome, detail=detail,
                           at=at, prev_hash=prev, entry_hash=entry_hash)
        await self._kv.put(_AUDIT_NS, f"{sequence:012d}", entry.as_dict())
        await self._kv.put(_META_NS, "head",
                           {"sequence": sequence, "hash": entry_hash})
        self._sequence = sequence
        self._head_hash = entry_hash
        return entry

    async def entries(self) -> list[AuditEntry]:
        out = []
        for key in sorted(await self._kv.keys(_AUDIT_NS)):
            doc = await self._kv.get(_AUDIT_NS, key)
            if doc is not None:
                out.append(AuditEntry.from_dict(doc))
        return out

    async def verify_integrity(self) -> tuple[bool, int | None]:
        """Walk the chain. Returns ``(ok, first_broken_sequence)``."""
        prev = _GENESIS
        expected_seq = 1
        for entry in await self.entries():
            if entry.sequence != expected_seq:
                return False, entry.sequence
            if entry.prev_hash != prev:
                return False, entry.sequence
            recomputed = _entry_hash(
                entry.sequence, entry.actor, entry.action, entry.resource,
                entry.outcome, entry.detail, entry.at, entry.prev_hash)
            if recomputed != entry.entry_hash:
                return False, entry.sequence
            prev = entry.entry_hash
            expected_seq += 1
        return True, None
