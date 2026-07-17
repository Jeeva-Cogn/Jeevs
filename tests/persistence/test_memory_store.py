"""SqliteMemoryStore honors the MemoryStore protocol semantics exactly —

the same behaviors the reference store proves, plus durability."""

from pathlib import Path

import pytest

from jeevs.memory import MemoryKind, MemoryQuery, MemoryRecord
from jeevs.persistence import SqliteMemoryStore


@pytest.fixture
def store(tmp_path: Path) -> SqliteMemoryStore:
    return SqliteMemoryStore(tmp_path / "memory.db")


def record(**overrides) -> MemoryRecord:
    fields = dict(
        kind=MemoryKind.SEMANTIC,
        subject="invoice-api",
        content="the invoice service uses keyset pagination on created_at",
        source="consolidation",
        confidence=0.9,
        tags=("postgres",),
    )
    fields.update(overrides)
    return MemoryRecord(**fields)


async def test_write_recall_roundtrip(store: SqliteMemoryStore) -> None:
    original = record()
    await store.write(original)
    results = await store.recall(MemoryQuery(kinds=(MemoryKind.SEMANTIC,)))
    assert len(results) == 1
    assert results[0] == original          # full-fidelity round trip


async def test_relevance_ranking(store: SqliteMemoryStore) -> None:
    await store.write(record(record_id="close", content="keyset pagination cursor"))
    await store.write(record(record_id="far", content="flutter widget rebuild"))
    results = await store.recall(MemoryQuery(
        kinds=(MemoryKind.SEMANTIC,), text="keyset pagination",
    ))
    assert [r.record_id for r in results] == ["close"]


async def test_filters(store: SqliteMemoryStore) -> None:
    await store.write(record(record_id="a", subject="invoice-api"))
    await store.write(record(record_id="b", subject="billing-app", tags=("flutter",)))
    await store.write(record(record_id="c", kind=MemoryKind.EPISODIC, confidence=0.3))

    by_subject = await store.recall(MemoryQuery(
        kinds=(MemoryKind.SEMANTIC,), subject="billing-app",
    ))
    assert [r.record_id for r in by_subject] == ["b"]

    by_tag = await store.recall(MemoryQuery(
        kinds=(MemoryKind.SEMANTIC,), tags=("flutter",),
    ))
    assert [r.record_id for r in by_tag] == ["b"]

    confident = await store.recall(MemoryQuery(
        kinds=(MemoryKind.EPISODIC,), min_confidence=0.5,
    ))
    assert confident == []


async def test_supersession_excludes_old_record(store: SqliteMemoryStore) -> None:
    old = record(record_id="old")
    await store.write(old)
    await store.write(record(
        record_id="new", supersedes="old",
        content="the invoice service migrated to offset-free pagination",
    ))
    results = await store.recall(MemoryQuery(kinds=(MemoryKind.SEMANTIC,)))
    assert [r.record_id for r in results] == ["new"]


async def test_forget_is_hard_delete(store: SqliteMemoryStore) -> None:
    await store.write(record(record_id="target"))
    assert await store.forget("target") is True
    assert await store.forget("target") is False
    assert await store.recall(MemoryQuery(kinds=(MemoryKind.SEMANTIC,))) == []


async def test_durability_across_reopen(tmp_path: Path) -> None:
    path = tmp_path / "memory.db"
    first = SqliteMemoryStore(path)
    await first.write(record(record_id="kept"))
    first.close()
    reopened = SqliteMemoryStore(path)
    results = await reopened.recall(MemoryQuery(kinds=(MemoryKind.SEMANTIC,)))
    assert [r.record_id for r in results] == ["kept"]
