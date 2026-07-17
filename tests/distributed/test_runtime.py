"""Distributed runtime: registration, heartbeats, discovery, load balancing,

worker execution, graceful shutdown, worker-failure auto-recovery."""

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
from jeevs.persistence import InMemoryKeyValueStore, SqliteKeyValueStore


@pytest.fixture
def kv(tmp_path):
    return SqliteKeyValueStore(tmp_path / "kv.db")


@pytest.fixture
def queue(kv):
    return DistributedQueue(kv)


@pytest.fixture
def registry(kv):
    return WorkerRegistry(kv, heartbeat_timeout=timedelta(seconds=30))


async def echo(payload: dict) -> dict:
    return {"echoed": payload, "tokens": 10}


# -- registration / discovery / heartbeats --------------------------------------

async def test_registration_and_discovery(registry) -> None:
    await registry.register("w1", capabilities=("python",), address="host:1")
    await registry.register("w2", capabilities=("flutter",))
    alive = await registry.alive_workers()
    assert {w.worker_id for w in alive} == {"w1", "w2"}
    assert (await registry.get("w1")).capabilities == ("python",)


async def test_heartbeat_liveness(kv) -> None:
    registry = WorkerRegistry(kv, heartbeat_timeout=timedelta(seconds=10))
    await registry.register("w1", capabilities=())
    now = datetime.now(UTC)
    # 20s later with no heartbeat → dead.
    later = now + timedelta(seconds=20)
    assert await registry.alive_workers(now=later) == []
    assert [w.worker_id for w in await registry.dead_workers(now=later)] == ["w1"]
    # A heartbeat revives liveness.
    await registry.heartbeat("w1")
    assert len(await registry.alive_workers()) == 1


async def test_capability_advertisement_and_lookup(registry) -> None:
    await registry.register("gpu-1", capabilities=("gpu", "python"))
    await registry.register("cpu-1", capabilities=("python",))
    gpu_workers = await registry.workers_with("gpu")
    assert [w.worker_id for w in gpu_workers] == ["gpu-1"]


# -- worker execution -----------------------------------------------------------

async def test_worker_claims_and_executes(queue, registry) -> None:
    worker = WorkerNode("w1", echo, queue=queue, registry=registry,
                        capabilities=("python",))
    await worker.start()
    task = await queue.enqueue({"job": "x"}, capabilities=("python",))
    claimed = await worker.run_once()
    assert claimed is True
    await worker._drain()          # let the in-flight handler finish
    done = await queue.get(task.task_id)
    assert done.state == TaskState.SUCCEEDED
    assert done.result["echoed"] == {"job": "x"}


async def test_worker_reports_handler_failure(queue, registry) -> None:
    async def broken(payload: dict) -> dict:
        raise RuntimeError("handler blew up")

    worker = WorkerNode("w1", broken, queue=queue, registry=registry)
    await worker.start()
    task = await queue.enqueue({"job": "x"})
    await worker.run_once()
    await worker._drain()
    done = await queue.get(task.task_id)
    assert done.state == TaskState.FAILED
    assert "handler blew up" in done.error


async def test_worker_respects_capabilities(queue, registry) -> None:
    worker = WorkerNode("w1", echo, queue=queue, registry=registry,
                        capabilities=("cpu",))
    await worker.start()
    await queue.enqueue({"job": "gpu"}, capabilities=("gpu",))
    # Nothing it can run.
    assert await worker.run_once() is False


async def test_max_concurrency_limits_in_flight(queue, registry) -> None:
    import asyncio
    gate = asyncio.Event()

    async def slow(payload: dict) -> dict:
        await gate.wait()
        return {"done": True}

    worker = WorkerNode("w1", slow, queue=queue, registry=registry,
                        max_concurrency=2)
    await worker.start()
    for _ in range(4):
        await queue.enqueue({"job": "x"})
    assert await worker.run_once() is True
    assert await worker.run_once() is True
    assert await worker.run_once() is False    # at capacity
    assert worker.active_tasks == 2
    gate.set()
    await worker._drain()


# -- graceful shutdown ----------------------------------------------------------

async def test_graceful_shutdown_drains_and_deregisters(queue, registry) -> None:
    import asyncio
    gate = asyncio.Event()
    finished = []

    async def slow(payload: dict) -> dict:
        await gate.wait()
        finished.append(payload["n"])
        return {"n": payload["n"]}

    worker = WorkerNode("w1", slow, queue=queue, registry=registry)
    await worker.start()
    await queue.enqueue({"n": 1})
    await worker.run_once()
    # Shut down while a task is in flight; stop() must drain it.
    stop_task = asyncio.ensure_future(worker.stop())
    await asyncio.sleep(0.01)
    gate.set()
    await stop_task
    assert finished == [1]                        # drained, not dropped
    assert await registry.get("w1") is None       # deregistered


# -- load balancing -------------------------------------------------------------

async def test_load_distribution_and_least_loaded(queue, registry) -> None:
    coord = Coordinator(queue, registry)
    await registry.register("busy", capabilities=("python",), max_concurrency=4)
    await registry.register("idle", capabilities=("python",), max_concurrency=4)
    await registry.heartbeat("busy", active_tasks=3)
    await registry.heartbeat("idle", active_tasks=0)

    dist = await coord.load_distribution()
    assert dist["busy"]["available"] == 1
    assert dist["idle"]["available"] == 4
    # Least loaded for python is the idle worker.
    chosen = await coord.least_loaded("python")
    assert chosen.worker_id == "idle"


async def test_pull_based_balancing_across_two_workers(queue, registry) -> None:
    w1 = WorkerNode("w1", echo, queue=queue, registry=registry)
    w2 = WorkerNode("w2", echo, queue=queue, registry=registry)
    await w1.start()
    await w2.start()
    for i in range(4):
        await queue.enqueue({"n": i})
    # Each worker claims two; work spreads without a central assigner.
    for _ in range(2):
        await w1.run_once()
        await w2.run_once()
    await w1._drain()
    await w2._drain()
    stats = await queue.stats()
    assert stats["succeeded"] == 4


# -- coordinator: discovery, dispatch, recovery ---------------------------------

async def test_coordinator_dispatch_and_capabilities(queue, registry) -> None:
    coord = Coordinator(queue, registry)
    await registry.register("w1", capabilities=("python", "docker"))
    assert await coord.capabilities_available() == {"python", "docker"}
    assert await coord.can_serve(("python",)) is True
    assert await coord.can_serve(("gpu",)) is False
    task = await coord.submit({"job": "x"}, capabilities=("python",))
    assert (await coord.result(task.task_id)).state == TaskState.QUEUED


async def test_auto_recovery_requeues_dead_worker_tasks(kv) -> None:
    queue = DistributedQueue(kv)
    registry = WorkerRegistry(kv, heartbeat_timeout=timedelta(seconds=10))
    coord = Coordinator(queue, registry, claim_timeout=timedelta(seconds=5))

    await registry.register("doomed", capabilities=("python",))
    task = await queue.enqueue({"job": "x"}, capabilities=("python",))
    await queue.claim("doomed", capabilities=("python",))

    # 60s later the worker has not heartbeat → dead; its task is recovered.
    later = datetime.now(UTC) + timedelta(seconds=60)
    report = await coord.recover(now=later)
    assert task.task_id in report["requeued"]
    assert "doomed" in report["reaped_workers"]
    assert (await queue.get(task.task_id)).state == TaskState.QUEUED
    assert await registry.get("doomed") is None


async def test_recovery_emits_events(kv) -> None:
    bus = EventBus()
    seen = []
    bus.subscribe("*", lambda e: seen.append(e.name))
    queue = DistributedQueue(kv)
    registry = WorkerRegistry(kv, heartbeat_timeout=timedelta(seconds=1))
    coord = Coordinator(queue, registry, bus=bus,
                        claim_timeout=timedelta(seconds=1))
    await registry.register("w", capabilities=())
    await queue.enqueue({"n": 1})
    await queue.claim("w")
    await coord.submit({"n": 2})
    later = datetime.now(UTC) + timedelta(seconds=10)
    await coord.recover(now=later)
    assert any("autonomy" in n for n in seen)


async def test_single_machine_in_memory_backend() -> None:
    # Every distributed capability works on one machine with an in-memory KV.
    kv = InMemoryKeyValueStore()
    queue = DistributedQueue(kv)
    registry = WorkerRegistry(kv)
    worker = WorkerNode("w1", echo, queue=queue, registry=registry)
    await worker.start()
    task = await queue.enqueue({"job": "local"})
    await worker.run_once()
    await worker._drain()
    assert (await queue.get(task.task_id)).state == TaskState.SUCCEEDED
