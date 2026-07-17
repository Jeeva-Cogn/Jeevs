"""Distributed queue: claim atomicity, priority, capabilities, backpressure."""

from datetime import UTC, datetime, timedelta

import pytest

from jeevs.distributed import DistributedQueue, QueueError, TaskState
from jeevs.persistence import SqliteKeyValueStore


@pytest.fixture
def queue(tmp_path):
    return DistributedQueue(SqliteKeyValueStore(tmp_path / "q.db"))


async def test_enqueue_and_claim(queue) -> None:
    task = await queue.enqueue({"work": "a"})
    claimed = await queue.claim("w1")
    assert claimed.task_id == task.task_id
    assert claimed.state == TaskState.CLAIMED
    assert claimed.claimed_by == "w1"
    assert claimed.attempts == 1


async def test_claim_is_exclusive(queue) -> None:
    await queue.enqueue({"work": "a"})
    first = await queue.claim("w1")
    second = await queue.claim("w2")
    assert first is not None
    assert second is None          # only one task; already claimed


async def test_priority_order(queue) -> None:
    await queue.enqueue({"n": "low"}, priority=1)
    await queue.enqueue({"n": "high"}, priority=10)
    await queue.enqueue({"n": "mid"}, priority=5)
    order = [(await queue.claim("w")).payload["n"] for _ in range(3)]
    assert order == ["high", "mid", "low"]


async def test_capability_matching(queue) -> None:
    await queue.enqueue({"n": "gpu"}, capabilities=("gpu",))
    # A worker without the capability cannot claim it.
    assert await queue.claim("w1", capabilities=("cpu",)) is None
    # A worker with it can.
    claimed = await queue.claim("w2", capabilities=("cpu", "gpu"))
    assert claimed.payload["n"] == "gpu"


async def test_complete_and_fail(queue) -> None:
    t1 = await queue.enqueue({"n": 1})
    t2 = await queue.enqueue({"n": 2})
    await queue.claim("w")
    await queue.claim("w")
    await queue.complete(t1.task_id, {"ok": True})
    await queue.fail(t2.task_id, "boom")
    assert (await queue.get(t1.task_id)).state == TaskState.SUCCEEDED
    assert (await queue.get(t1.task_id)).result == {"ok": True}
    assert (await queue.get(t2.task_id)).state == TaskState.FAILED
    assert (await queue.get(t2.task_id)).error == "boom"


async def test_backpressure(tmp_path) -> None:
    queue = DistributedQueue(SqliteKeyValueStore(tmp_path / "q.db"), max_depth=2)
    await queue.enqueue({"n": 1})
    await queue.enqueue({"n": 2})
    with pytest.raises(QueueError, match="backpressure"):
        await queue.enqueue({"n": 3})
    # Completing one frees a slot.
    await queue.claim("w")
    completed = (await queue.pending())
    # depth counts queued+claimed; complete one to free space.
    task = await queue.claim("w")
    await queue.complete(task.task_id, {})
    await queue.enqueue({"n": 4})       # now fits
    assert completed is not None


async def test_requeue_stale_recovers_orphaned_tasks(queue) -> None:
    task = await queue.enqueue({"n": 1})
    await queue.claim("dead-worker")
    # The worker is not in the alive set → the task is orphaned.
    requeued = await queue.requeue_stale(
        claimed_before=datetime.now(UTC) + timedelta(seconds=1),
        alive_workers=set())
    assert requeued == [task.task_id]
    assert (await queue.get(task.task_id)).state == TaskState.QUEUED
    # It can be claimed again; attempts increments.
    reclaimed = await queue.claim("live-worker", capabilities=())
    assert reclaimed.attempts == 2


async def test_stats(queue) -> None:
    await queue.enqueue({"n": 1})
    await queue.enqueue({"n": 2})
    await queue.claim("w")
    stats = await queue.stats()
    assert stats["queued"] == 1
    assert stats["claimed"] == 1


async def test_durability_across_reopen(tmp_path) -> None:
    q1 = DistributedQueue(SqliteKeyValueStore(tmp_path / "q.db"))
    task = await q1.enqueue({"work": "persistent"})
    # A fresh queue over the same store sees the task.
    q2 = DistributedQueue(SqliteKeyValueStore(tmp_path / "q.db"))
    claimed = await q2.claim("w")
    assert claimed.task_id == task.task_id
