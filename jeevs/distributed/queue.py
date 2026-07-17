"""Distributed work queue — durable, claim-based, priority-ordered.

The transport for distribution is the operating system's own durable
persistence: a queue over the frozen :class:`jeevs.persistence.KeyValueStore`.
This is not simulated. Workers in separate processes pointed at the same
SQLite (WAL) or PostgreSQL store genuinely share one queue; on a single
machine, in-process workers share an in-memory or file store. The *logic* —
claiming, completion, priority, backpressure, stale-claim recovery — is
identical either way.

Atomicity: a claim is a check-and-set (read the item, verify it is
unclaimed, write it back claimed). Within one process an ``asyncio.Lock``
serialises claims so two local workers never take the same task. Across
processes, atomicity is the backend's — the SQLite/PostgreSQL row write is
the commit point; two coordinators sharing a store must use a transactional
backend for cross-process exclusivity. This is stated, not hidden.
"""

from __future__ import annotations

import asyncio
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from jeevs.persistence import KeyValueStore

_QUEUE_NS = "dist-queue"


class TaskState(StrEnum):
    QUEUED = "queued"
    CLAIMED = "claimed"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class QueueError(RuntimeError):
    """Backpressure limit reached, or an operation on an unknown task."""


@dataclass(frozen=True, slots=True)
class QueuedTask:
    """One unit of distributable work."""

    task_id: str
    payload: dict[str, Any]
    capabilities: tuple[str, ...] = ()   # capabilities a worker must advertise
    priority: int = 0                    # higher runs first
    state: str = TaskState.QUEUED
    claimed_by: str = ""
    claimed_at: str | None = None
    attempts: int = 0
    result: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    enqueued_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    def as_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id, "payload": self.payload,
            "capabilities": list(self.capabilities), "priority": self.priority,
            "state": self.state, "claimed_by": self.claimed_by,
            "claimed_at": self.claimed_at, "attempts": self.attempts,
            "result": self.result, "error": self.error,
            "enqueued_at": self.enqueued_at,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> QueuedTask:
        return cls(
            task_id=data["task_id"], payload=data["payload"],
            capabilities=tuple(data["capabilities"]), priority=data["priority"],
            state=data["state"], claimed_by=data["claimed_by"],
            claimed_at=data["claimed_at"], attempts=data["attempts"],
            result=data["result"], error=data["error"],
            enqueued_at=data["enqueued_at"])


class DistributedQueue:
    """A durable, priority-ordered, claim-based queue over the KV layer."""

    def __init__(self, kv: KeyValueStore, *, max_depth: int = 0) -> None:
        self._kv = kv
        self._max_depth = max_depth          # 0 = unbounded (no backpressure)
        self._lock = asyncio.Lock()

    async def enqueue(self, payload: dict[str, Any], *,
                      capabilities: tuple[str, ...] = (), priority: int = 0,
                      task_id: str | None = None) -> QueuedTask:
        async with self._lock:
            if self._max_depth:
                depth = await self._depth()
                if depth >= self._max_depth:
                    raise QueueError(
                        f"backpressure: queue depth {depth} >= max {self._max_depth}")
            task = QueuedTask(
                task_id=task_id or uuid.uuid4().hex[:16], payload=payload,
                capabilities=capabilities, priority=priority)
            await self._kv.put(_QUEUE_NS, task.task_id, task.as_dict())
            return task

    async def claim(self, worker_id: str, *,
                    capabilities: tuple[str, ...] = ()) -> QueuedTask | None:
        """Atomically claim the highest-priority queued task this worker can

        run (its capabilities cover the task's requirements). None if idle."""
        provided = set(capabilities)
        async with self._lock:
            candidates = [
                t for t in await self._all()
                if t.state == TaskState.QUEUED
                and set(t.capabilities) <= provided
            ]
            if not candidates:
                return None
            # Highest priority first, then oldest (FIFO within a priority).
            candidates.sort(key=lambda t: (-t.priority, t.enqueued_at))
            chosen = candidates[0]
            claimed = QueuedTask(
                task_id=chosen.task_id, payload=chosen.payload,
                capabilities=chosen.capabilities, priority=chosen.priority,
                state=TaskState.CLAIMED, claimed_by=worker_id,
                claimed_at=datetime.now(UTC).isoformat(),
                attempts=chosen.attempts + 1, enqueued_at=chosen.enqueued_at)
            await self._kv.put(_QUEUE_NS, claimed.task_id, claimed.as_dict())
            return claimed

    async def complete(self, task_id: str, result: dict[str, Any]) -> None:
        await self._transition(task_id, TaskState.SUCCEEDED, result=result)

    async def fail(self, task_id: str, error: str) -> None:
        await self._transition(task_id, TaskState.FAILED, error=error)

    async def requeue(self, task_id: str) -> None:
        """Return a claimed task to the queue (recovery / worker loss)."""
        async with self._lock:
            task = await self._get(task_id)
            requeued = QueuedTask(
                task_id=task.task_id, payload=task.payload,
                capabilities=task.capabilities, priority=task.priority,
                state=TaskState.QUEUED, attempts=task.attempts,
                enqueued_at=task.enqueued_at)
            await self._kv.put(_QUEUE_NS, task_id, requeued.as_dict())

    async def requeue_stale(self, *, claimed_before: datetime,
                            alive_workers: set[str]) -> list[str]:
        """Requeue tasks claimed by a dead worker or held past the timeout.

        Returns the ids requeued — the queue half of auto-recovery."""
        requeued: list[str] = []
        for task in await self._all():
            if task.state != TaskState.CLAIMED:
                continue
            stale = (task.claimed_at is not None
                     and _parse(task.claimed_at) < claimed_before)
            orphaned = task.claimed_by not in alive_workers
            if stale or orphaned:
                await self.requeue(task.task_id)
                requeued.append(task.task_id)
        return requeued

    async def get(self, task_id: str) -> QueuedTask:
        async with self._lock:
            return await self._get(task_id)

    async def pending(self) -> list[QueuedTask]:
        return [t for t in await self._all() if t.state == TaskState.QUEUED]

    async def depth(self) -> int:
        return await self._depth()

    async def stats(self) -> dict[str, int]:
        counts = {s.value: 0 for s in TaskState}
        for task in await self._all():
            counts[task.state] += 1
        return counts

    # -- internals --------------------------------------------------------------

    async def _transition(self, task_id: str, state: TaskState, *,
                          result: dict[str, Any] | None = None,
                          error: str = "") -> None:
        async with self._lock:
            task = await self._get(task_id)
            updated = QueuedTask(
                task_id=task.task_id, payload=task.payload,
                capabilities=task.capabilities, priority=task.priority,
                state=state, claimed_by=task.claimed_by,
                claimed_at=task.claimed_at, attempts=task.attempts,
                result=result or {}, error=error, enqueued_at=task.enqueued_at)
            await self._kv.put(_QUEUE_NS, task_id, updated.as_dict())

    async def _get(self, task_id: str) -> QueuedTask:
        doc = await self._kv.get(_QUEUE_NS, task_id)
        if doc is None:
            raise QueueError(f"no task {task_id!r}")
        return QueuedTask.from_dict(doc)

    async def _all(self) -> list[QueuedTask]:
        out = []
        for key in await self._kv.keys(_QUEUE_NS):
            doc = await self._kv.get(_QUEUE_NS, key)
            if doc is not None:
                out.append(QueuedTask.from_dict(doc))
        return out

    async def _depth(self) -> int:
        return sum(1 for t in await self._all()
                   if t.state in (TaskState.QUEUED, TaskState.CLAIMED))


def _parse(iso: str) -> datetime:
    dt = datetime.fromisoformat(iso)
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
