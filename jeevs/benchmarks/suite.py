"""The benchmark laboratory — real measurements of real operations.

Each benchmark exercises an actual subsystem on the machine it runs on:
persistence round-trips hit a real SQLite store, queue operations run the
real claim path, the scheduler runs a real tick, and startup boots a real
(keyless) platform. Nothing is stubbed to look fast. ``scale`` trades
precision for speed so the same code runs as a quick CI smoke test or a
fuller reporting run.
"""

from __future__ import annotations

import asyncio
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from jeevs.benchmarks.harness import (
    BenchmarkReport,
    BenchmarkResult,
    environment,
    measure,
    measure_async,
)


async def _bench_kv_roundtrip(iters: int) -> BenchmarkResult:
    from jeevs.persistence import SqliteKeyValueStore

    with tempfile.TemporaryDirectory() as tmp:
        store = SqliteKeyValueStore(Path(tmp) / "bench.db")
        counter = {"n": 0}

        async def op() -> None:
            n = counter["n"]
            counter["n"] += 1
            await store.put("bench", f"k{n}", {"v": n})
            await store.get("bench", f"k{n}")

        return await measure_async("persistence.kv_roundtrip", op,
                                   iterations=iters, warmup=max(2, iters // 10))


async def _bench_queue(iters: int) -> BenchmarkResult:
    from jeevs.distributed import DistributedQueue
    from jeevs.persistence import InMemoryKeyValueStore

    queue = DistributedQueue(InMemoryKeyValueStore())
    counter = {"n": 0}

    async def op() -> None:
        counter["n"] += 1
        task = await queue.enqueue({"n": counter["n"]})
        claimed = await queue.claim("w")
        if claimed is not None:
            await queue.complete(claimed.task_id, {"ok": True})
        _ = task

    return await measure_async("distributed.queue_enqueue_claim", op,
                               iterations=iters, warmup=max(2, iters // 10))


async def _bench_memory(iters: int) -> BenchmarkResult:
    from jeevs.memory import (
        InMemoryMemoryStore,
        MemoryKind,
        MemoryQuery,
        MemoryRecord,
    )

    store = InMemoryMemoryStore()
    counter = {"n": 0}
    query = MemoryQuery(kinds=(MemoryKind.SEMANTIC,), subject="bench", limit=10)

    async def op() -> None:
        n = counter["n"]
        counter["n"] += 1
        await store.write(MemoryRecord(
            kind=MemoryKind.SEMANTIC, subject="bench", content=f"item {n}",
            source="benchmark"))
        await store.recall(query)

    return await measure_async("memory.write_recall", op,
                               iterations=iters, warmup=max(2, iters // 10))


async def _bench_scheduler_tick(iters: int) -> BenchmarkResult:
    from datetime import UTC, datetime, timedelta

    from jeevs.distributed import DistributedQueue, Scheduler
    from jeevs.persistence import InMemoryKeyValueStore

    kv = InMemoryKeyValueStore()
    scheduler = Scheduler(kv, DistributedQueue(kv))
    start = datetime(2026, 1, 1, tzinfo=UTC)
    await scheduler.schedule_interval("job", 60, {"k": "v"}, now=start)
    clock = {"t": start}

    async def op() -> None:
        clock["t"] += timedelta(seconds=61)
        await scheduler.tick(now=clock["t"])

    return await measure_async("scheduler.tick", op,
                               iterations=iters, warmup=max(2, iters // 10))


def _bench_cron_parse(iters: int) -> BenchmarkResult:
    from datetime import UTC, datetime

    from jeevs.distributed import CronExpression

    moment = datetime(2026, 1, 1, tzinfo=UTC)

    def op() -> None:
        expr = CronExpression.parse("*/5 9-17 * * 1-5")
        expr.next_after(moment)

    return measure("scheduler.cron_parse_next", op,
                   iterations=iters, warmup=max(2, iters // 10))


def _bench_content_hash(iters: int) -> BenchmarkResult:
    from jeevs.security.crypto import sha256_hex

    payload = b"jeevs artifact payload " * 64

    def op() -> None:
        sha256_hex(payload)

    return measure("artifacts.content_hash", op,
                   iterations=iters, warmup=max(2, iters // 10))


async def _bench_event_publish(iters: int) -> BenchmarkResult:
    from jeevs.events import Event, EventBus
    from jeevs.events.types import EventCategory

    bus = EventBus()
    seen = {"n": 0}

    async def _sub(_event: Event) -> None:
        seen["n"] += 1

    for _ in range(5):
        bus.subscribe("*", _sub)
    event = Event("bench.event", EventCategory.LIFECYCLE, {"k": "v"})

    async def op() -> None:
        await bus.publish(event)

    return await measure_async("events.publish_fanout5", op,
                               iterations=iters, warmup=max(2, iters // 10))


async def _bench_startup(iters: int) -> BenchmarkResult:
    from jeevs.platform import JeevsPlatform

    async def op() -> None:
        with tempfile.TemporaryDirectory() as tmp:
            platform_ = JeevsPlatform(state_dir=Path(tmp))
            await platform_.start()
            await platform_.stop()

    # Startup is heavy: cap iterations regardless of scale.
    n = min(iters, 5)
    return await measure_async("platform.startup", op,
                               iterations=n, warmup=1)


# name -> (async?, coroutine/function producing a BenchmarkResult)
_BENCHMARKS: dict[str, Callable[[int], Any]] = {
    "persistence.kv_roundtrip": _bench_kv_roundtrip,
    "distributed.queue_enqueue_claim": _bench_queue,
    "memory.write_recall": _bench_memory,
    "scheduler.tick": _bench_scheduler_tick,
    "scheduler.cron_parse_next": _bench_cron_parse,
    "artifacts.content_hash": _bench_content_hash,
    "events.publish_fanout5": _bench_event_publish,
    "platform.startup": _bench_startup,
}


async def _run_one(fn: Callable[[int], Any], iters: int) -> BenchmarkResult:
    result = fn(iters)
    if asyncio.iscoroutine(result):
        result = await result
    assert isinstance(result, BenchmarkResult)
    return result


async def run_benchmarks_async(*, scale: int = 100,
                               selected: list[str] | None = None
                               ) -> BenchmarkReport:
    names = selected or list(_BENCHMARKS)
    results = [await _run_one(_BENCHMARKS[name], scale)
               for name in names if name in _BENCHMARKS]
    return BenchmarkReport(results=tuple(results), env=environment())


def run_benchmarks(*, scale: int = 100,
                   selected: list[str] | None = None) -> BenchmarkReport:
    return asyncio.run(run_benchmarks_async(scale=scale, selected=selected))


def benchmark_names() -> list[str]:
    return list(_BENCHMARKS)
