"""Scheduler: cron, interval, and delayed jobs submitted onto the queue.

    python -m examples.scheduler_jobs
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any


async def main() -> dict[str, Any]:
    from jeevs.distributed import DistributedQueue, Scheduler
    from jeevs.persistence import InMemoryKeyValueStore

    kv = InMemoryKeyValueStore()
    queue = DistributedQueue(kv)
    scheduler = Scheduler(kv, queue)

    start = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
    await scheduler.schedule_cron("nightly", "0 0 * * *", {"job": "backup"},
                                  now=start)
    await scheduler.schedule_interval("poll", 300, {"job": "poll"}, now=start)

    # Tick once, an hour later — the interval job is due, the nightly is not.
    report = await scheduler.tick(now=start + timedelta(hours=1))
    depth = await queue.depth()
    result = {"submitted": list(report.submitted), "queue_depth": depth}
    print(f"tick submitted {report.submitted}; queue depth={depth}")
    return result


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
