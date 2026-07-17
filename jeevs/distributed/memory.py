"""Distributed memory — replication, cache, snapshots, sync, conflict rules.

The frozen memory store (:class:`jeevs.memory.MemoryStore`) is a local,
versioned, relevance-ranked record store. This module distributes it by
owning the *write path*: writes go through a replicated store that fans out
to every replica and appends to a durable journal over the KV layer. The
journal is the shared source of truth — snapshots are journal reads, sync is
journal replay, and version history is the ordered journal entries for a
subject. Nothing is simulated: replicas are real stores, the journal is real
durable state, and cross-process sync works over a shared journal.

Conflict resolution is deterministic and stated: when two writes to the same
record id disagree, the higher-confidence record wins; ties break to the
newer ``created_at``. Supersession (the store's own versioning) is preserved
because superseded records are journalled too.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from jeevs.memory import MemoryQuery, MemoryRecord, MemoryStore
from jeevs.persistence import KeyValueStore
from jeevs.persistence.serialization import decode_memory_record, encode_memory_record

_JOURNAL_NS = "dist-memory-journal"
_JOURNAL_META = "dist-memory-meta"
_CACHE_NS = "dist-cache"


# -- conflict resolution --------------------------------------------------------

def resolve_conflict(existing: MemoryRecord, incoming: MemoryRecord) -> MemoryRecord:
    """Deterministic winner between two records with the same id.

    Higher confidence wins; ties break to the newer ``created_at``; a final
    tie breaks to the record id ordering so the result is fully determined."""
    if incoming.confidence != existing.confidence:
        return incoming if incoming.confidence > existing.confidence else existing
    if incoming.created_at != existing.created_at:
        return incoming if incoming.created_at > existing.created_at else existing
    return incoming if incoming.record_id >= existing.record_id else existing


# -- durable journal ------------------------------------------------------------

@dataclass(frozen=True, slots=True)
class JournalEntry:
    sequence: int
    op: str                              # "write" | "forget"
    record_id: str
    subject: str
    record: dict[str, Any] | None        # encoded MemoryRecord, or None for forget
    at: str


class MemoryJournal:
    """Durable append-only log of memory operations — the shared truth."""

    def __init__(self, kv: KeyValueStore) -> None:
        self._kv = kv
        self._sequence = 0
        self._loaded = False

    async def _ensure(self) -> None:
        if self._loaded:
            return
        meta = await self._kv.get(_JOURNAL_META, "sequence")
        self._sequence = int(meta["value"]) if meta else 0
        self._loaded = True

    async def append_write(self, record: MemoryRecord) -> int:
        return await self._append("write", record.record_id, record.subject,
                                  encode_memory_record(record))

    async def append_forget(self, record_id: str) -> int:
        return await self._append("forget", record_id, "", None)

    async def _append(self, op: str, record_id: str, subject: str,
                      encoded: dict[str, Any] | None) -> int:
        await self._ensure()
        self._sequence += 1
        entry = JournalEntry(sequence=self._sequence, op=op, record_id=record_id,
                             subject=subject, record=encoded,
                             at=datetime.now(UTC).isoformat())
        await self._kv.put(_JOURNAL_NS, f"{self._sequence:012d}", {
            "sequence": entry.sequence, "op": entry.op,
            "record_id": entry.record_id, "subject": entry.subject,
            "record": entry.record, "at": entry.at})
        await self._kv.put(_JOURNAL_META, "sequence", {"value": self._sequence})
        return self._sequence

    async def entries(self, *, after: int = 0) -> list[JournalEntry]:
        out = []
        for key in await self._kv.keys(_JOURNAL_NS):
            if int(key) <= after:
                continue
            doc = await self._kv.get(_JOURNAL_NS, key)
            if doc is not None:
                out.append(JournalEntry(**doc))
        return out

    async def head(self) -> int:
        await self._ensure()
        return self._sequence

    async def history(self, subject: str) -> list[MemoryRecord]:
        """Every version written for a subject, in write order — the version

        history the local store hides once records are superseded."""
        out = []
        for entry in await self.entries():
            if entry.op == "write" and entry.subject == subject and entry.record:
                out.append(decode_memory_record(entry.record))
        return out

    async def snapshot(self) -> list[JournalEntry]:
        """A point-in-time snapshot of the whole journal."""
        return await self.entries()


# -- replicated store -----------------------------------------------------------

class ReplicatedMemoryStore:
    """A :class:`MemoryStore` that fans writes to replicas and a journal.

    Reads serve from the primary (the first store); writes and forgets apply
    to every replica and append to the journal. Satisfies the frozen
    ``MemoryStore`` protocol, so it drops in anywhere a store is expected."""

    def __init__(self, stores: Sequence[MemoryStore], *,
                 journal: MemoryJournal | None = None) -> None:
        if not stores:
            raise ValueError("ReplicatedMemoryStore needs at least one store")
        self._stores = tuple(stores)
        self._journal = journal

    @property
    def primary(self) -> MemoryStore:
        return self._stores[0]

    async def write(self, record: MemoryRecord) -> None:
        for store in self._stores:
            await store.write(record)
        if self._journal is not None:
            await self._journal.append_write(record)

    async def recall(self, query: MemoryQuery) -> list[MemoryRecord]:
        return await self.primary.recall(query)

    async def forget(self, record_id: str) -> bool:
        removed = False
        for store in self._stores:
            removed = await store.forget(record_id) or removed
        if self._journal is not None:
            await self._journal.append_forget(record_id)
        return removed


# -- synchronizer ---------------------------------------------------------------

class MemorySynchronizer:
    """Brings a store up to date with a journal, resolving conflicts.

    Replays journal entries the target has not applied. A write whose record
    id already exists is resolved by :func:`resolve_conflict`; a forget is
    applied. Tracks the last-applied sequence per target so sync is
    incremental and idempotent."""

    def __init__(self, journal: MemoryJournal) -> None:
        self._journal = journal

    async def sync(self, target: MemoryStore, *, target_id: str,
                   kv: KeyValueStore) -> dict[str, int]:
        cursor_doc = await kv.get("dist-memory-cursor", target_id)
        last = int(cursor_doc["value"]) if cursor_doc else 0
        applied = conflicts = forgotten = 0
        head = last
        for entry in await self._journal.entries(after=last):
            head = entry.sequence
            if entry.op == "forget":
                await target.forget(entry.record_id)
                forgotten += 1
                continue
            if entry.record is None:
                continue
            incoming = decode_memory_record(entry.record)
            existing = await _lookup(target, incoming)
            if existing is not None and existing.record_id == incoming.record_id:
                winner = resolve_conflict(existing, incoming)
                if winner.record_id == incoming.record_id and winner is incoming:
                    await target.write(incoming)
                conflicts += 1
            else:
                await target.write(incoming)
                applied += 1
        await kv.put("dist-memory-cursor", target_id, {"value": head})
        return {"applied": applied, "conflicts": conflicts,
                "forgotten": forgotten, "head": head}


async def _lookup(store: MemoryStore, record: MemoryRecord) -> MemoryRecord | None:
    for candidate in await store.recall(MemoryQuery(
            kinds=(record.kind,), subject=record.subject, limit=1000)):
        if candidate.record_id == record.record_id:
            return candidate
    return None


# -- distributed cache ----------------------------------------------------------

@dataclass(frozen=True, slots=True)
class CacheEntry:
    value: Any
    expires_at: float                    # monotonic-independent unix ts; 0 = never


class DistributedCache:
    """A TTL cache over the shared KV layer — one cache across processes."""

    def __init__(self, kv: KeyValueStore, *, namespace: str = _CACHE_NS,
                 default_ttl_seconds: float = 0.0) -> None:
        self._kv = kv
        self._ns = namespace
        self._default_ttl = default_ttl_seconds

    async def set(self, key: str, value: Any, *,
                  ttl_seconds: float | None = None) -> None:
        ttl = self._default_ttl if ttl_seconds is None else ttl_seconds
        expires = (time.time() + ttl) if ttl > 0 else 0.0
        await self._kv.put(self._ns, key, {"value": value, "expires_at": expires,
                                           "id": uuid.uuid4().hex})

    async def get(self, key: str, *, now: float | None = None) -> Any:
        doc = await self._kv.get(self._ns, key)
        if doc is None:
            return None
        moment = time.time() if now is None else now
        if doc["expires_at"] and doc["expires_at"] < moment:
            await self._kv.delete(self._ns, key)
            return None
        return doc["value"]

    async def delete(self, key: str) -> bool:
        return await self._kv.delete(self._ns, key)

    async def invalidate_all(self) -> int:
        keys = await self._kv.keys(self._ns)
        for key in keys:
            await self._kv.delete(self._ns, key)
        return len(keys)
