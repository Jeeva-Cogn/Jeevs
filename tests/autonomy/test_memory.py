"""Tiered memory manager over the frozen memory and run stores."""

from datetime import UTC, datetime, timedelta

import pytest

from jeevs.autonomy import MemoryManager, MemoryUnavailable
from jeevs.memory import InMemoryMemoryStore, MemoryKind, MemoryRecord
from jeevs.persistence import SqliteMemoryStore
from jeevs.routing import TaskClass
from jeevs.workflow import (
    InMemoryRunStore,
    StepSpec,
    WorkflowRun,
    WorkflowSpec,
)


@pytest.fixture
def store(tmp_path):
    return SqliteMemoryStore(tmp_path / "memory.db")


@pytest.fixture
def manager(store):
    return MemoryManager(store)


async def test_short_term_conversation(manager) -> None:
    await manager.remember_turn("sess-1", "user", "build the invoices API")
    await manager.remember_turn("sess-1", "assistant", "planning now")
    await manager.remember_turn("sess-2", "user", "unrelated")
    turns = await manager.conversation("sess-1")
    assert len(turns) == 2
    assert all(t.kind is MemoryKind.EPISODIC for t in turns)


async def test_short_term_task_memory(manager) -> None:
    await manager.remember_task("run-9", "step contract produced OpenAPI")
    notes = await manager.task_memory("run-9")
    assert len(notes) == 1
    assert "OpenAPI" in notes[0].content


async def test_long_term_facts_and_versioning(manager) -> None:
    first = await manager.remember_fact("invoice-api",
                                        "uses keyset pagination")
    # A correction supersedes; the old fact drops out of recall.
    await manager.remember_fact("invoice-api",
                                "migrated to cursor pagination",
                                supersedes=first.record_id)
    facts = await manager.project_memory("invoice-api")
    assert len(facts) == 1
    assert "cursor" in facts[0].content


async def test_preferences(manager) -> None:
    pref = await manager.remember_preference("global",
                                             "prefer FastAPI over Flask")
    await manager.remember_preference("global", "prefer Flask",
                                      supersedes=pref.record_id)
    prefs = await manager.preferences("global")
    assert len(prefs) == 1
    assert "Flask" in prefs[0].content


async def test_working_memory_reads_the_run_store() -> None:
    runs = InMemoryRunStore()
    spec = WorkflowSpec(name="w", steps=(
        StepSpec("a", "do a", TaskClass.CODE_GENERATION),))
    spec.validate()
    run = WorkflowRun(spec=spec)
    await runs.save(run)
    manager = MemoryManager(InMemoryMemoryStore(), runs)

    working = await manager.working_state(run.run_id)
    assert working.run_id == run.run_id
    assert await manager.active_runs() == [run.run_id]


async def test_working_memory_requires_a_run_store(manager) -> None:
    with pytest.raises(MemoryUnavailable, match="requires a RunStore"):
        await manager.working_state("run-x")
    assert await manager.active_runs() == []


async def test_working_memory_unknown_run() -> None:
    manager = MemoryManager(InMemoryMemoryStore(), InMemoryRunStore())
    with pytest.raises(MemoryUnavailable, match="no active run"):
        await manager.working_state("ghost")


async def test_cross_tier_recall_ranks_by_relevance(manager) -> None:
    await manager.remember_fact("invoice-api", "keyset pagination on created_at")
    await manager.remember_task("run-1", "flutter widget rebuild issue")
    hits = await manager.recall("keyset pagination", subject="invoice-api")
    assert hits and "keyset" in hits[0].content


async def test_summarize_is_extractive_and_honest(manager) -> None:
    empty = await manager.summarize("nothing")
    assert empty.record_count == 0
    assert "no memory" in empty.digest

    for i in range(3):
        await manager.remember_fact("invoice-api", f"fact number {i}",
                                    confidence=0.5 + i * 0.1)
    summary = await manager.summarize("invoice-api")
    assert summary.record_count == 3
    assert summary.kinds == ("semantic",)
    assert summary.latest is not None
    # Highest-confidence content appears; nothing is invented.
    assert "fact number 2" in summary.digest


async def test_expire_removes_only_old_records(store) -> None:
    manager = MemoryManager(store)
    old = MemoryRecord(
        kind=MemoryKind.EPISODIC, subject="sess", content="ancient",
        source="t", tags=("short-term", "task"),
        created_at=datetime.now(UTC) - timedelta(days=10),
    )
    fresh = MemoryRecord(
        kind=MemoryKind.EPISODIC, subject="sess", content="recent",
        source="t", tags=("short-term", "task"),
    )
    await store.write(old)
    await store.write(fresh)

    removed = await manager.expire("sess", older_than=timedelta(days=1))
    assert removed == 1
    remaining = await manager.task_memory("sess")
    assert [r.content for r in remaining] == ["recent"]
