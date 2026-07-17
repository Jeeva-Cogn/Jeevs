"""Worker node — claims distributable tasks and runs them for real.

A worker registers its capabilities, heartbeats, claims the highest-priority
task it can run from the shared queue, executes it through an **injected
handler** (never a fake), reports the result, and shuts down gracefully by
draining in-flight work before deregistering. The loop is drivable one step
at a time (:meth:`run_once`) for deterministic tests and as a continuous
background loop (:meth:`run`) in production; both use the same real claim →
execute → report path.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from jeevs.distributed.queue import DistributedQueue
from jeevs.distributed.registry import WorkerRegistry

# A handler turns a task payload into a result. Real work only.
WorkerHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]


class WorkerNode:
    def __init__(
        self,
        worker_id: str,
        handler: WorkerHandler,
        *,
        queue: DistributedQueue,
        registry: WorkerRegistry,
        capabilities: tuple[str, ...] = (),
        max_concurrency: int = 4,
        address: str = "in-process",
        poll_interval: float = 0.05,
    ) -> None:
        self.worker_id = worker_id
        self._handler = handler
        self._queue = queue
        self._registry = registry
        self._capabilities = capabilities
        self._max_concurrency = max_concurrency
        self._address = address
        self._poll_interval = poll_interval
        self._in_flight: set[asyncio.Task[None]] = set()
        self._draining = False
        self._stopped = asyncio.Event()

    @property
    def active_tasks(self) -> int:
        return len(self._in_flight)

    async def start(self) -> None:
        await self._registry.register(
            self.worker_id, capabilities=self._capabilities,
            address=self._address, max_concurrency=self._max_concurrency)

    async def heartbeat(self) -> None:
        await self._registry.heartbeat(
            self.worker_id, active_tasks=self.active_tasks,
            draining=self._draining)

    async def run_once(self) -> bool:
        """Claim and dispatch at most one task. Returns True if one was

        claimed. Deterministic step for tests and for a custom scheduler."""
        if self._draining or self.active_tasks >= self._max_concurrency:
            return False
        task = await self._queue.claim(self.worker_id,
                                       capabilities=self._capabilities)
        if task is None:
            return False
        handle = asyncio.ensure_future(self._execute(task.task_id, task.payload))
        self._in_flight.add(handle)
        handle.add_done_callback(self._in_flight.discard)
        return True

    async def _execute(self, task_id: str, payload: dict[str, Any]) -> None:
        try:
            result = await self._handler(payload)
        except Exception as exc:  # noqa: BLE001 — reported, never crashes the node
            await self._queue.fail(task_id, f"{type(exc).__name__}: {exc}")
            return
        await self._queue.complete(task_id, result)

    async def run(self) -> None:
        """Continuous claim loop until :meth:`stop`. Heartbeats each cycle."""
        await self.start()
        while not self._draining:
            await self.heartbeat()
            claimed = await self.run_once()
            if not claimed:
                await asyncio.sleep(self._poll_interval)
        await self._drain()
        self._stopped.set()

    async def stop(self) -> None:
        """Graceful shutdown: stop claiming, drain in-flight, deregister."""
        self._draining = True
        await self.heartbeat()          # advertise draining
        await self._drain()
        await self._registry.deregister(self.worker_id)

    async def _drain(self) -> None:
        if self._in_flight:
            await asyncio.gather(*list(self._in_flight), return_exceptions=True)

    async def wait_stopped(self) -> None:
        await self._stopped.wait()
