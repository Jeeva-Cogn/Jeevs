"""Coordinator — dispatch, discovery, load reporting, and auto-recovery.

The coordinator is the control side of the distributed runtime: it enqueues
work, discovers live workers and their capabilities, reports load
distribution, and recovers work orphaned by a lost worker. It holds no
worker state of its own — everything is read from the durable registry and
queue, so any process running a coordinator sees the same cluster.

Load balancing here is *pull-based*: idle workers claim the highest-priority
task they can run, which balances naturally without a central assigner. The
coordinator adds the *push-side* view — which capabilities are covered, which
worker has spare capacity — and the recovery loop that keeps the queue
honest when a worker dies mid-task.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from jeevs.autonomy.events import AutonomyEvents, autonomy_event
from jeevs.distributed.queue import DistributedQueue, QueuedTask
from jeevs.distributed.registry import WorkerInfo, WorkerRegistry
from jeevs.events import EventBus


class Coordinator:
    def __init__(self, queue: DistributedQueue, registry: WorkerRegistry, *,
                 bus: EventBus | None = None,
                 claim_timeout: timedelta = timedelta(seconds=60)) -> None:
        self._queue = queue
        self._registry = registry
        self._bus = bus
        self._claim_timeout = claim_timeout

    # -- dispatch ---------------------------------------------------------------

    async def submit(self, payload: dict[str, Any], *,
                     capabilities: tuple[str, ...] = (), priority: int = 0,
                     task_id: str | None = None) -> QueuedTask:
        task = await self._queue.enqueue(
            payload, capabilities=capabilities, priority=priority,
            task_id=task_id)
        await self._emit(AutonomyEvents.TASK_STARTED,
                         {"task_id": task.task_id, "distributed": True})
        return task

    async def result(self, task_id: str) -> QueuedTask:
        return await self._queue.get(task_id)

    # -- discovery / load -------------------------------------------------------

    async def workers(self, *, now: datetime | None = None) -> list[WorkerInfo]:
        return await self._registry.alive_workers(now=now)

    async def capabilities_available(self, *, now: datetime | None = None
                                    ) -> set[str]:
        caps: set[str] = set()
        for worker in await self._registry.alive_workers(now=now):
            caps.update(worker.capabilities)
        return caps

    async def can_serve(self, capabilities: tuple[str, ...], *,
                        now: datetime | None = None) -> bool:
        """Whether any live worker advertises every required capability."""
        required = set(capabilities)
        for worker in await self._registry.alive_workers(now=now):
            if required <= set(worker.capabilities):
                return True
        return not required

    async def load_distribution(self, *, now: datetime | None = None
                               ) -> dict[str, dict[str, int]]:
        return {
            w.worker_id: {
                "active": w.active_tasks,
                "capacity": w.max_concurrency,
                "available": w.available_slots(),
            }
            for w in await self._registry.alive_workers(now=now)
        }

    async def least_loaded(self, capability: str, *,
                           now: datetime | None = None) -> WorkerInfo | None:
        """The live worker with the most spare capacity for a capability."""
        candidates = [
            w for w in await self._registry.workers_with(capability, now=now)
            if w.available_slots() > 0]
        if not candidates:
            return None
        return max(candidates, key=lambda w: w.available_slots())

    # -- recovery ---------------------------------------------------------------

    async def recover(self, *, now: datetime | None = None) -> dict[str, Any]:
        """Reap dead workers and requeue their in-flight tasks.

        The auto-recovery half of the runtime: a task claimed by a worker
        that stopped heartbeating (or held past the claim timeout) returns to
        the queue for another worker to take."""
        moment = now or datetime.now(UTC)
        alive = {w.worker_id for w in await self._registry.alive_workers(now=moment)}
        requeued = await self._queue.requeue_stale(
            claimed_before=moment - self._claim_timeout, alive_workers=alive)
        reaped = await self._registry.reap_dead(now=moment)
        if requeued:
            await self._emit(AutonomyEvents.RUN_RESUMED,
                             {"requeued": requeued, "reaped": reaped})
        return {"requeued": requeued, "reaped_workers": reaped}

    async def queue_stats(self) -> dict[str, int]:
        return await self._queue.stats()

    async def _emit(self, name: str, payload: dict[str, Any]) -> None:
        if self._bus is not None:
            await self._bus.publish(autonomy_event(
                name, payload=payload, source="distributed.coordinator"))
