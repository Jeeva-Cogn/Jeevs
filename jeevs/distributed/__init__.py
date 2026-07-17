"""The distributed runtime — Jeevs coordinated across workers and processes.

Phase 6 evolves Jeevs into a distributed operating system by composing its
own durable persistence and event bus as the coordination transport. This is
not simulated distribution: workers in separate processes pointed at the same
SQLite (WAL) or PostgreSQL store share one queue and one registry; on a
single machine, in-process workers share an in-memory or file store. The
coordination *logic* — claim-based queues, heartbeats, discovery,
load reporting, graceful shutdown, and auto-recovery of orphaned work — is
identical in both, and every capability runs on one machine.

- :class:`DistributedQueue` — durable, priority-ordered, claim-based work
  queue with backpressure.
- :class:`WorkerRegistry` — registration, heartbeats, capability
  advertisement, and heartbeat-based discovery.
- :class:`WorkerNode` — claims tasks it can run, executes them through an
  injected handler (real work only), and drains gracefully on shutdown.
- :class:`Coordinator` — dispatch, discovery, load reporting, and the
  recovery loop that requeues work from lost workers.
"""

from jeevs.distributed.coordinator import Coordinator
from jeevs.distributed.cron import CronError, CronExpression
from jeevs.distributed.memory import (
    CacheEntry,
    DistributedCache,
    JournalEntry,
    MemoryJournal,
    MemorySynchronizer,
    ReplicatedMemoryStore,
    resolve_conflict,
)
from jeevs.distributed.queue import (
    DistributedQueue,
    QueuedTask,
    QueueError,
    TaskState,
)
from jeevs.distributed.registry import WorkerInfo, WorkerRegistry
from jeevs.distributed.scheduler import (
    ScheduledJob,
    Scheduler,
    SchedulerError,
    TickReport,
    TriggerKind,
)
from jeevs.distributed.worker import WorkerHandler, WorkerNode

__all__ = [
    "CacheEntry",
    "Coordinator",
    "CronError",
    "CronExpression",
    "DistributedCache",
    "DistributedQueue",
    "JournalEntry",
    "MemoryJournal",
    "MemorySynchronizer",
    "ReplicatedMemoryStore",
    "QueueError",
    "QueuedTask",
    "ScheduledJob",
    "Scheduler",
    "SchedulerError",
    "TaskState",
    "TickReport",
    "TriggerKind",
    "WorkerHandler",
    "WorkerInfo",
    "WorkerNode",
    "WorkerRegistry",
    "resolve_conflict",
]
