"""Distributed memory: replication, journal, sync, conflict, cache, snapshots."""

from datetime import UTC, datetime

import pytest

from jeevs.distributed import (
    DistributedCache,
    MemoryJournal,
    MemorySynchronizer,
    ReplicatedMemoryStore,
    resolve_conflict,
)
from jeevs.memory import InMemoryMemoryStore, MemoryKind, MemoryQuery, MemoryRecord
from jeevs.persistence import InMemoryKeyValueStore, SqliteKeyValueStore


def record(rid="r1", subject="proj", content="a fact", confidence=0.8,
           created=None) -> MemoryRecord:
    return MemoryRecord(
        kind=MemoryKind.SEMANTIC, subject=subject, content=content,
        source="t", confidence=confidence, record_id=rid,
        created_at=created or datetime.now(UTC))


# -- conflict resolution --------------------------------------------------------

def test_conflict_higher_confidence_wins() -> None:
    low = record(confidence=0.5, content="low")
    high = record(confidence=0.9, content="high")
    assert resolve_conflict(low, high).content == "high"
    assert resolve_conflict(high, low).content == "high"


def test_conflict_ties_break_to_newer() -> None:
    older = record(confidence=0.8, content="old",
                   created=datetime(2026, 1, 1, tzinfo=UTC))
    newer = record(confidence=0.8, content="new",
                   created=datetime(2026, 6, 1, tzinfo=UTC))
    assert resolve_conflict(older, newer).content == "new"


# -- replication ----------------------------------------------------------------

async def test_replication_writes_to_all_stores() -> None:
    a, b, c = InMemoryMemoryStore(), InMemoryMemoryStore(), InMemoryMemoryStore()
    replicated = ReplicatedMemoryStore([a, b, c])
    await replicated.write(record())
    q = MemoryQuery(kinds=(MemoryKind.SEMANTIC,), subject="proj")
    for store in (a, b, c):
        assert len(await store.recall(q)) == 1


async def test_replication_forget_propagates() -> None:
    a, b = InMemoryMemoryStore(), InMemoryMemoryStore()
    replicated = ReplicatedMemoryStore([a, b])
    await replicated.write(record())
    assert await replicated.forget("r1") is True
    q = MemoryQuery(kinds=(MemoryKind.SEMANTIC,), subject="proj")
    assert await a.recall(q) == []
    assert await b.recall(q) == []


# -- journal / version history / snapshots --------------------------------------

async def test_journal_records_version_history() -> None:
    kv = InMemoryKeyValueStore()
    journal = MemoryJournal(kv)
    replicated = ReplicatedMemoryStore([InMemoryMemoryStore()], journal=journal)
    await replicated.write(record(content="v1"))
    await replicated.write(record(rid="r2", content="v2"))
    history = await journal.history("proj")
    assert [r.content for r in history] == ["v1", "v2"]
    assert await journal.head() == 2


async def test_journal_survives_restart() -> None:
    import pathlib
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path = pathlib.Path(d) / "kv.db"
        j1 = MemoryJournal(SqliteKeyValueStore(path))
        rep = ReplicatedMemoryStore([InMemoryMemoryStore()], journal=j1)
        await rep.write(record())
        # A fresh journal over the same store continues the sequence.
        j2 = MemoryJournal(SqliteKeyValueStore(path))
        assert await j2.head() == 1
        seq = await j2.append_write(record(rid="r2"))
        assert seq == 2


async def test_snapshot_captures_journal() -> None:
    kv = InMemoryKeyValueStore()
    journal = MemoryJournal(kv)
    rep = ReplicatedMemoryStore([InMemoryMemoryStore()], journal=journal)
    await rep.write(record())
    await rep.write(record(rid="r2"))
    snapshot = await journal.snapshot()
    assert [e.record_id for e in snapshot] == ["r1", "r2"]


# -- synchronization ------------------------------------------------------------

async def test_sync_brings_a_replica_up_to_date() -> None:
    kv = InMemoryKeyValueStore()
    journal = MemoryJournal(kv)
    primary = InMemoryMemoryStore()
    rep = ReplicatedMemoryStore([primary], journal=journal)
    await rep.write(record(rid="r1"))
    await rep.write(record(rid="r2"))

    # A lagging replica syncs from the journal.
    replica = InMemoryMemoryStore()
    syncer = MemorySynchronizer(journal)
    report = await syncer.sync(replica, target_id="replica-1", kv=kv)
    assert report["applied"] == 2
    q = MemoryQuery(kinds=(MemoryKind.SEMANTIC,), subject="proj")
    assert {r.record_id for r in await replica.recall(q)} == {"r1", "r2"}


async def test_sync_is_incremental_and_idempotent() -> None:
    kv = InMemoryKeyValueStore()
    journal = MemoryJournal(kv)
    rep = ReplicatedMemoryStore([InMemoryMemoryStore()], journal=journal)
    await rep.write(record(rid="r1"))
    replica = InMemoryMemoryStore()
    syncer = MemorySynchronizer(journal)
    first = await syncer.sync(replica, target_id="r", kv=kv)
    assert first["applied"] == 1
    # No new entries → a second sync applies nothing.
    second = await syncer.sync(replica, target_id="r", kv=kv)
    assert second["applied"] == 0
    # A new write then syncs incrementally.
    await rep.write(record(rid="r2"))
    third = await syncer.sync(replica, target_id="r", kv=kv)
    assert third["applied"] == 1


async def test_sync_applies_forgets() -> None:
    kv = InMemoryKeyValueStore()
    journal = MemoryJournal(kv)
    primary = InMemoryMemoryStore()
    rep = ReplicatedMemoryStore([primary], journal=journal)
    await rep.write(record(rid="r1"))
    replica = InMemoryMemoryStore()
    syncer = MemorySynchronizer(journal)
    await syncer.sync(replica, target_id="r", kv=kv)
    await rep.forget("r1")
    report = await syncer.sync(replica, target_id="r", kv=kv)
    assert report["forgotten"] == 1
    q = MemoryQuery(kinds=(MemoryKind.SEMANTIC,), subject="proj")
    assert await replica.recall(q) == []


# -- distributed cache ----------------------------------------------------------

async def test_cache_set_get_delete() -> None:
    cache = DistributedCache(InMemoryKeyValueStore())
    await cache.set("k", {"v": 1})
    assert await cache.get("k") == {"v": 1}
    assert await cache.delete("k") is True
    assert await cache.get("k") is None


async def test_cache_ttl_expiry() -> None:
    cache = DistributedCache(InMemoryKeyValueStore())
    import time
    await cache.set("k", "v", ttl_seconds=100)
    now = time.time()
    assert await cache.get("k", now=now + 50) == "v"      # still fresh
    assert await cache.get("k", now=now + 150) is None    # expired
    # Expiry deleted it.
    assert await cache.get("k") is None


async def test_cache_invalidate_all() -> None:
    cache = DistributedCache(InMemoryKeyValueStore())
    await cache.set("a", 1)
    await cache.set("b", 2)
    assert await cache.invalidate_all() == 2
    assert await cache.get("a") is None


async def test_cache_shared_across_instances() -> None:
    kv = InMemoryKeyValueStore()
    writer = DistributedCache(kv)
    reader = DistributedCache(kv)
    await writer.set("shared", 42)
    # A separate cache object over the same KV sees the value.
    assert await reader.get("shared") == 42


def test_replicated_store_requires_a_store() -> None:
    with pytest.raises(ValueError, match="at least one store"):
        ReplicatedMemoryStore([])
