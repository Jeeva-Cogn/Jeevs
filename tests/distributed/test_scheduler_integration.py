"""Scheduler → queue → worker: a scheduled job runs on a real worker.

The Phase 6D scheduler and the Phase 6A runtime compose: a due job is
enqueued onto the same :class:`DistributedQueue` a :class:`WorkerNode` claims
from, so scheduling is just deferred submission into the distributed runtime.
These tests drive that seam end-to-end over a shared durable store.
"""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from jeevs.distributed import (
    DistributedQueue,
    Scheduler,
    TaskState,
    WorkerNode,
    WorkerRegistry,
)
from jeevs.persistence import SqliteKeyValueStore


@pytest.fixture
def kv(tmp_path):
    return SqliteKeyValueStore(tmp_path / "sched.db")


@pytest.fixture
def queue(kv):
    return DistributedQueue(kv)


@pytest.fixture
def scheduler(kv, queue):
    return Scheduler(kv, queue)


async def _run(payload: dict) -> dict:
    return {"ran": payload["_job_id"], "tokens": 1}


async def _settle(worker: WorkerNode) -> None:
    while worker.active_tasks:
        await asyncio.sleep(0)


async def test_due_job_is_submitted_and_run_by_a_worker(
    kv, queue, scheduler
) -> None:
    registry = WorkerRegistry(kv, heartbeat_timeout=timedelta(seconds=30))
    worker = WorkerNode("w1", _run, queue=queue, registry=registry,
                        capabilities=("build",))
    await worker.start()

    start = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    await scheduler.schedule_after(
        "nightly-build", 60, {"target": "app"}, capabilities=("build",),
        now=start)

    # Before the delay elapses the job is not yet due.
    early = await scheduler.tick(now=start + timedelta(seconds=30))
    assert early.submitted == ()
    assert await worker.run_once() is False

    # Once due, the tick enqueues it and the worker runs it for real.
    report = await scheduler.tick(now=start + timedelta(seconds=90))
    assert "nightly-build" in report.submitted
    assert await worker.run_once() is True
    await _settle(worker)

    stats = await queue.stats()
    assert stats[TaskState.SUCCEEDED.value] == 1
    pending = [t for t in await queue.pending()]
    assert pending == []  # nothing left queued


async def test_interval_job_reschedules_after_each_tick(scheduler) -> None:
    start = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
    await scheduler.schedule_interval("poll", 300, {"k": "v"}, now=start)

    first = await scheduler.tick(now=start + timedelta(seconds=301))
    assert "poll" in first.submitted

    # Immediately after, it is not due again (next_run moved forward).
    again = await scheduler.tick(now=start + timedelta(seconds=302))
    assert "poll" not in again.submitted

    # After another full interval it fires once more.
    later = await scheduler.tick(now=start + timedelta(seconds=650))
    assert "poll" in later.submitted


async def test_disabled_job_is_never_submitted(scheduler) -> None:
    start = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
    await scheduler.schedule_after("one-off", 10, {"x": 1}, now=start)
    await scheduler.set_enabled("one-off", False)

    report = await scheduler.tick(now=start + timedelta(seconds=60))
    assert report.submitted == ()

    # Re-enabling lets the now-overdue job through.
    await scheduler.set_enabled("one-off", True)
    report = await scheduler.tick(now=start + timedelta(seconds=61))
    assert "one-off" in report.submitted
