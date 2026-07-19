"""Reference store implementations: memory recall semantics and run store."""

import pytest

from jeevs.memory import InMemoryMemoryStore, MemoryKind, MemoryQuery, MemoryRecord
from jeevs.routing import TaskClass
from jeevs.workflow import (
    InMemoryRunStore,
    RunStatus,
    StepSpec,
    UnknownRunError,
    WorkflowRun,
    WorkflowSpec,
)


def record(subject: str, content: str, *, kind: MemoryKind = MemoryKind.EPISODIC,
           confidence: float = 0.7, supersedes: str | None = None,
           tags: tuple[str, ...] = ()) -> MemoryRecord:
    return MemoryRecord(
        kind=kind, subject=subject, content=content, source="test",
        confidence=confidence, supersedes=supersedes, tags=tags,
    )


async def test_recall_filters_and_ranks() -> None:
    store = InMemoryMemoryStore()
    relevant = record("api", "fastapi deploy succeeded with three retries")
    other_subject = record("mobile", "flutter build fixed")
    low_confidence = record("api", "fastapi deploy guess", confidence=0.2)
    await store.write(relevant)
    await store.write(other_subject)
    await store.write(low_confidence)

    results = await store.recall(MemoryQuery(
        kinds=(MemoryKind.EPISODIC,), subject="api",
        text="fastapi deploy", min_confidence=0.5,
    ))
    assert [r.record_id for r in results] == [relevant.record_id]


async def test_supersession_hides_the_old_record() -> None:
    store = InMemoryMemoryStore()
    original = record("api", "timeout is 30s")
    await store.write(original)
    correction = record("api", "timeout is 60s", supersedes=original.record_id)
    await store.write(correction)

    results = await store.recall(MemoryQuery(kinds=(MemoryKind.EPISODIC,), subject="api"))
    assert [r.record_id for r in results] == [correction.record_id]


async def test_forget_is_a_hard_delete() -> None:
    store = InMemoryMemoryStore()
    rec = record("api", "sensitive detail")
    await store.write(rec)
    assert await store.forget(rec.record_id) is True
    assert await store.forget(rec.record_id) is False
    results = await store.recall(MemoryQuery(kinds=(MemoryKind.EPISODIC,)))
    assert results == []


async def test_run_store_round_trip_and_active_listing() -> None:
    store = InMemoryRunStore()
    spec = WorkflowSpec("t", (StepSpec("a", "step a", TaskClass.CLASSIFICATION),))
    spec.validate()
    run = WorkflowRun(spec)
    await store.save(run)
    assert await store.load(run.run_id) is run
    assert await store.list_active() == [run.run_id]
    run.status = RunStatus.SUCCEEDED
    await store.save(run)
    assert await store.list_active() == []
    with pytest.raises(UnknownRunError):
        await store.load("missing")
