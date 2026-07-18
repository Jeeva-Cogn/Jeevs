"""Distributed runtime: enqueue work, run a worker, collect results.

Shows the whole claim → execute → complete loop over an in-memory store.
Swap the store for SQLite/Postgres and the same code coordinates across
processes — no other change.

    python -m examples.distributed_queue
"""

from __future__ import annotations

import asyncio
from typing import Any


async def main() -> dict[str, Any]:
    from jeevs.distributed import (
        Coordinator,
        DistributedQueue,
        TaskState,
        WorkerNode,
        WorkerRegistry,
    )
    from jeevs.persistence import InMemoryKeyValueStore

    kv = InMemoryKeyValueStore()
    queue = DistributedQueue(kv)
    registry = WorkerRegistry(kv)
    coord = Coordinator(queue, registry)

    async def handler(payload: dict[str, Any]) -> dict[str, Any]:
        return {"doubled": payload["n"] * 2}

    worker = WorkerNode("w1", handler, queue=queue, registry=registry,
                        capabilities=("math",))
    await worker.start()

    for n in range(5):
        await coord.submit({"n": n}, capabilities=("math",))

    processed = 0
    while await worker.run_once():
        while worker.active_tasks:
            await asyncio.sleep(0)
        processed += 1

    stats = await coord.queue_stats()
    result = {"processed": processed,
              "succeeded": stats.get(TaskState.SUCCEEDED.value, 0)}
    print(f"processed {processed} tasks; {result['succeeded']} succeeded")
    return result


if __name__ == "__main__":
    asyncio.run(main())
