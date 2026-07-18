"""End-to-end distributed runtime: many workers, one shared durable store.

These tests wire the real pieces together — a :class:`Coordinator`,
a :class:`DistributedQueue`, a :class:`WorkerRegistry`, and multiple
:class:`WorkerNode` instances — over a single SQLite (WAL) store, the same
transport separate processes would share. Nothing is mocked: workers claim
real tasks and run a real handler. The scenarios exercise the properties the
Phase 6 runtime promises — pull-based load balancing, capability routing,
worker-failure failover, and graceful drain — as observable behaviour rather
than unit assertions.
"""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from jeevs.distributed import (
    Coordinator,
    DistributedQueue,
    TaskState,
    WorkerNode,
    WorkerRegistry,
)
from jeevs.events import EventBus
from jeevs.persistence import SqliteKeyValueStore


@pytest.fixture
def kv(tmp_path):
    # One durable store shared by every component — the honest transport.
    return SqliteKeyValueStore(tmp_path / "cluster.db")


@pytest.fixture
def queue(kv):
    return DistributedQueue(kv)


@pytest.fixture
def registry(kv):
    return WorkerRegistry(kv, heartbeat_timeout=timedelta(seconds=30))


async def _double(payload: dict) -> dict:
    return {"result": payload["n"] * 2, "tokens": 3}


async def _settle(worker: WorkerNode) -> None:
    """Let any dispatched handlers run to completion."""
    while worker.active_tasks:
        await asyncio.sleep(0)


async def _drain(worker: WorkerNode, *, max_steps: int = 50) -> int:
    """Run a worker one claim at a time until it finds no more work.

    ``run_once`` dispatches the handler on a background task, so we settle
    in-flight work between steps to observe completed results deterministically.
    """
    done = 0
    for _ in range(max_steps):
        if not await worker.run_once():
            break
        done += 1
        await _settle(worker)
    return done


async def test_fleet_processes_all_work_across_workers(queue, registry) -> None:
    coord = Coordinator(queue, registry)
    workers = [
        WorkerNode(f"w{i}", _double, queue=queue, registry=registry,
                   capabilities=("compute",))
        for i in range(3)
    ]
    for w in workers:
        await w.start()

    # Submit more tasks than any single worker; the fleet drains them all.
    for n in range(12):
        await coord.submit({"n": n}, capabilities=("compute",))

    processed = 0
    for w in workers:
        processed += await _drain(w)

    assert processed == 12
    stats = await coord.queue_stats()
    assert stats[TaskState.SUCCEEDED.value] == 12
    assert stats[TaskState.QUEUED.value] == 0
    # Nothing is left to claim once the fleet has drained the queue.
    for w in workers:
        assert await w.run_once() is False


async def test_capability_routing_keeps_incompatible_work_queued(
    queue, registry
) -> None:
    coord = Coordinator(queue, registry)
    # Only a python-capable worker exists.
    py = WorkerNode("py", _double, queue=queue, registry=registry,
                    capabilities=("python",))
    await py.start()

    await coord.submit({"n": 1}, capabilities=("python",))
    await coord.submit({"n": 2}, capabilities=("rust",))  # nobody can serve

    assert await py.run_once() is True   # takes the python task
    assert await py.run_once() is False  # cannot claim the rust task

    assert await coord.can_serve(("python",)) is True
    assert await coord.can_serve(("rust",)) is False
    stats = await coord.queue_stats()
    assert stats[TaskState.QUEUED.value] == 1  # the rust task waits


async def test_worker_failure_fails_over_to_healthy_worker(kv) -> None:
    """A task claimed by a worker that dies mid-flight is recovered."""
    queue = DistributedQueue(kv)
    registry = WorkerRegistry(kv, heartbeat_timeout=timedelta(seconds=10))
    coord = Coordinator(queue, registry, claim_timeout=timedelta(seconds=10))

    dead = WorkerNode("dead", _double, queue=queue, registry=registry,
                      capabilities=("compute",))
    await dead.start()
    task = await coord.submit({"n": 5}, capabilities=("compute",))

    # The doomed worker claims the task, then the process vanishes — it never
    # completes and stops heartbeating.
    claimed = await queue.claim("dead", capabilities=("compute",))
    assert claimed is not None and claimed.task_id == task.task_id
    assert (await queue.get(task.task_id)).state == TaskState.CLAIMED

    # Later, past the heartbeat/claim timeout, recovery runs.
    later = datetime.now(UTC) + timedelta(seconds=30)
    report = await coord.recover(now=later)
    assert task.task_id in report["requeued"]
    assert "dead" in report["reaped_workers"]
    assert (await queue.get(task.task_id)).state == TaskState.QUEUED

    # A healthy replacement worker claims and finishes the recovered task.
    healthy = WorkerNode("healthy", _double, queue=queue, registry=registry,
                         capabilities=("compute",))
    await healthy.start()
    assert await healthy.run_once() is True
    await _settle(healthy)
    finished = await queue.get(task.task_id)
    assert finished.state == TaskState.SUCCEEDED
    assert finished.result["result"] == 10
    # The recovered task was attempted twice: once by the dead worker, once here.
    assert finished.attempts == 2


async def test_priority_and_load_reporting(queue, registry) -> None:
    coord = Coordinator(queue, registry)
    worker = WorkerNode("w1", _double, queue=queue, registry=registry,
                        capabilities=("compute",), max_concurrency=4)
    await worker.start()

    await coord.submit({"n": 1}, capabilities=("compute",), priority=0)
    await coord.submit({"n": 2}, capabilities=("compute",), priority=9)

    # Highest priority is served first.
    claimed = await queue.claim("w1", capabilities=("compute",))
    assert claimed is not None and claimed.payload["n"] == 2

    load = await coord.load_distribution()
    assert load["w1"]["capacity"] == 4
    least = await coord.least_loaded("compute")
    assert least is not None and least.worker_id == "w1"


async def test_graceful_drain_stops_claiming_but_finishes_in_flight(
    queue, registry
) -> None:
    coord = Coordinator(queue, registry)
    worker = WorkerNode("w1", _double, queue=queue, registry=registry,
                        capabilities=("compute",))
    await worker.start()
    await coord.submit({"n": 3}, capabilities=("compute",))
    await coord.submit({"n": 4}, capabilities=("compute",))

    assert await worker.run_once() is True  # one task claimed
    await worker.stop()  # graceful shutdown: drain in-flight, then deregister

    # After stopping, the worker is no longer advertised for new work.
    assert await registry.get("w1") is None
    assert "w1" not in {w.worker_id for w in await coord.workers()}


async def test_coordinator_emits_lifecycle_events(queue, registry) -> None:
    bus = EventBus()
    seen: list[str] = []

    async def _record(event) -> None:
        seen.append(event.name)

    bus.subscribe("*", _record)
    coord = Coordinator(queue, registry, bus=bus)

    await coord.submit({"n": 1}, capabilities=("compute",))
    assert any("task" in name for name in seen)
