"""Worker registry — registration, heartbeats, discovery, capabilities.

A durable registry over the frozen KV layer, so workers in separate
processes register into the same table a coordinator reads. Registration
advertises a worker's capabilities; a heartbeat is a timestamped write;
discovery is a read of the live set (those whose last heartbeat is within
the liveness window). Nothing here is simulated — a heartbeat is a real
periodic write, and liveness is computed from real timestamps.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from jeevs.persistence import KeyValueStore

_WORKERS_NS = "dist-workers"


@dataclass(frozen=True, slots=True)
class WorkerInfo:
    worker_id: str
    capabilities: tuple[str, ...]
    address: str                         # host:port or in-process handle id
    max_concurrency: int
    registered_at: str
    last_heartbeat: str
    active_tasks: int = 0
    draining: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "worker_id": self.worker_id,
            "capabilities": list(self.capabilities),
            "address": self.address,
            "max_concurrency": self.max_concurrency,
            "registered_at": self.registered_at,
            "last_heartbeat": self.last_heartbeat,
            "active_tasks": self.active_tasks,
            "draining": self.draining,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorkerInfo:
        return cls(
            worker_id=data["worker_id"],
            capabilities=tuple(data["capabilities"]),
            address=data["address"],
            max_concurrency=data["max_concurrency"],
            registered_at=data["registered_at"],
            last_heartbeat=data["last_heartbeat"],
            active_tasks=data["active_tasks"],
            draining=data["draining"])

    def available_slots(self) -> int:
        return 0 if self.draining else max(0, self.max_concurrency - self.active_tasks)


class WorkerRegistry:
    """Durable worker registration with heartbeat-based liveness."""

    def __init__(self, kv: KeyValueStore, *,
                 heartbeat_timeout: timedelta = timedelta(seconds=30)) -> None:
        self._kv = kv
        self._timeout = heartbeat_timeout

    async def register(self, worker_id: str, *, capabilities: tuple[str, ...],
                       address: str = "in-process",
                       max_concurrency: int = 4) -> WorkerInfo:
        now = datetime.now(UTC).isoformat()
        info = WorkerInfo(
            worker_id=worker_id, capabilities=capabilities, address=address,
            max_concurrency=max_concurrency, registered_at=now,
            last_heartbeat=now)
        await self._kv.put(_WORKERS_NS, worker_id, info.as_dict())
        return info

    async def heartbeat(self, worker_id: str, *, active_tasks: int | None = None,
                        draining: bool | None = None) -> None:
        info = await self._require(worker_id)
        updated = WorkerInfo(
            worker_id=info.worker_id, capabilities=info.capabilities,
            address=info.address, max_concurrency=info.max_concurrency,
            registered_at=info.registered_at,
            last_heartbeat=datetime.now(UTC).isoformat(),
            active_tasks=info.active_tasks if active_tasks is None else active_tasks,
            draining=info.draining if draining is None else draining)
        await self._kv.put(_WORKERS_NS, worker_id, updated.as_dict())

    async def deregister(self, worker_id: str) -> bool:
        return await self._kv.delete(_WORKERS_NS, worker_id)

    async def get(self, worker_id: str) -> WorkerInfo | None:
        doc = await self._kv.get(_WORKERS_NS, worker_id)
        return WorkerInfo.from_dict(doc) if doc else None

    async def all_workers(self) -> list[WorkerInfo]:
        out = []
        for key in await self._kv.keys(_WORKERS_NS):
            doc = await self._kv.get(_WORKERS_NS, key)
            if doc is not None:
                out.append(WorkerInfo.from_dict(doc))
        return out

    async def alive_workers(self, *, now: datetime | None = None
                           ) -> list[WorkerInfo]:
        """Discovery: workers heartbeating within the liveness window."""
        cutoff = (now or datetime.now(UTC)) - self._timeout
        return [w for w in await self.all_workers()
                if _parse(w.last_heartbeat) >= cutoff]

    async def dead_workers(self, *, now: datetime | None = None
                          ) -> list[WorkerInfo]:
        cutoff = (now or datetime.now(UTC)) - self._timeout
        return [w for w in await self.all_workers()
                if _parse(w.last_heartbeat) < cutoff]

    async def workers_with(self, capability: str, *,
                           now: datetime | None = None) -> list[WorkerInfo]:
        return [w for w in await self.alive_workers(now=now)
                if capability in w.capabilities]

    async def reap_dead(self, *, now: datetime | None = None) -> list[str]:
        """Remove dead workers from the registry; returns their ids."""
        reaped = []
        for worker in await self.dead_workers(now=now):
            await self._kv.delete(_WORKERS_NS, worker.worker_id)
            reaped.append(worker.worker_id)
        return reaped

    async def _require(self, worker_id: str) -> WorkerInfo:
        info = await self.get(worker_id)
        if info is None:
            raise KeyError(f"worker {worker_id!r} is not registered")
        return info


def _parse(iso: str) -> datetime:
    dt = datetime.fromisoformat(iso)
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


__all__ = ["WorkerInfo", "WorkerRegistry"]
