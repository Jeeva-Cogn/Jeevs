"""Production scheduler — recurring, delayed, and dependent job dispatch.

The scheduler decides *when* work enters the distributed queue; the workers
decide *how* it runs. It composes :class:`DistributedQueue` (submission,
backpressure) and its own durable job table over the KV layer. A tick is
deterministic and driven by a real clock the caller supplies — there is no
hidden background timer to fake; :meth:`tick` is called on an interval (by
the platform, a Routine, or a test with a controlled ``now``), and it
submits exactly the jobs that are due and admissible.

Supported: recurring jobs (cron via :class:`CronExpression`, or fixed
interval), delayed / one-shot execution, per-submission priority, job-level
dependencies (a job waits for its predecessors to succeed), quotas (max runs
per rolling window), per-job concurrency limits, and backpressure (a full
queue defers a due job to the next tick instead of overflowing).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

from jeevs.distributed.cron import CronExpression
from jeevs.distributed.queue import DistributedQueue, QueueError, TaskState
from jeevs.persistence import KeyValueStore

_JOBS_NS = "scheduler-jobs"


class TriggerKind(StrEnum):
    CRON = "cron"
    INTERVAL = "interval"
    ONCE = "once"


class SchedulerError(ValueError):
    pass


@dataclass(slots=True)
class ScheduledJob:
    job_id: str
    payload: dict[str, Any]
    trigger_kind: str
    trigger_value: str                   # cron string | interval seconds | ISO ts
    capabilities: tuple[str, ...] = ()
    priority: int = 0
    depends_on: tuple[str, ...] = ()
    quota_per_window: int = 0            # 0 = unlimited
    quota_window_seconds: int = 3600
    max_concurrent: int = 0              # 0 = unlimited
    enabled: bool = True
    next_run: str | None = None
    last_run: str | None = None
    last_task_id: str = ""
    run_count: int = 0
    recent_runs: tuple[str, ...] = ()    # ISO timestamps within the window
    submitted_tasks: tuple[str, ...] = ()

    def as_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id, "payload": self.payload,
            "trigger_kind": self.trigger_kind, "trigger_value": self.trigger_value,
            "capabilities": list(self.capabilities), "priority": self.priority,
            "depends_on": list(self.depends_on),
            "quota_per_window": self.quota_per_window,
            "quota_window_seconds": self.quota_window_seconds,
            "max_concurrent": self.max_concurrent, "enabled": self.enabled,
            "next_run": self.next_run, "last_run": self.last_run,
            "last_task_id": self.last_task_id, "run_count": self.run_count,
            "recent_runs": list(self.recent_runs),
            "submitted_tasks": list(self.submitted_tasks),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ScheduledJob:
        return cls(
            job_id=data["job_id"], payload=data["payload"],
            trigger_kind=data["trigger_kind"], trigger_value=data["trigger_value"],
            capabilities=tuple(data["capabilities"]), priority=data["priority"],
            depends_on=tuple(data["depends_on"]),
            quota_per_window=data["quota_per_window"],
            quota_window_seconds=data["quota_window_seconds"],
            max_concurrent=data["max_concurrent"], enabled=data["enabled"],
            next_run=data["next_run"], last_run=data["last_run"],
            last_task_id=data["last_task_id"], run_count=data["run_count"],
            recent_runs=tuple(data["recent_runs"]),
            submitted_tasks=tuple(data["submitted_tasks"]))


@dataclass(frozen=True, slots=True)
class TickReport:
    submitted: tuple[str, ...]           # job ids submitted this tick
    deferred: tuple[tuple[str, str], ...]  # (job_id, reason) deferred this tick


class Scheduler:
    def __init__(self, kv: KeyValueStore, queue: DistributedQueue) -> None:
        self._kv = kv
        self._queue = queue

    # -- scheduling -------------------------------------------------------------

    async def schedule_cron(self, job_id: str, cron: str,
                            payload: dict[str, Any], *,
                            now: datetime | None = None, **opts: Any
                            ) -> ScheduledJob:
        expr = CronExpression.parse(cron)     # validates
        moment = now or datetime.now(UTC)
        job = ScheduledJob(
            job_id=job_id, payload=payload, trigger_kind=TriggerKind.CRON,
            trigger_value=cron, next_run=expr.next_after(moment).isoformat(),
            **_job_opts(opts))
        await self._save(job)
        return job

    async def schedule_interval(self, job_id: str, seconds: float,
                                payload: dict[str, Any], *,
                                now: datetime | None = None, **opts: Any
                                ) -> ScheduledJob:
        moment = now or datetime.now(UTC)
        job = ScheduledJob(
            job_id=job_id, payload=payload, trigger_kind=TriggerKind.INTERVAL,
            trigger_value=str(seconds),
            next_run=(moment + timedelta(seconds=seconds)).isoformat(),
            **_job_opts(opts))
        await self._save(job)
        return job

    async def schedule_once(self, job_id: str, at: datetime,
                            payload: dict[str, Any], **opts: Any
                            ) -> ScheduledJob:
        job = ScheduledJob(
            job_id=job_id, payload=payload, trigger_kind=TriggerKind.ONCE,
            trigger_value=at.isoformat(), next_run=at.isoformat(),
            **_job_opts(opts))
        await self._save(job)
        return job

    async def schedule_after(self, job_id: str, delay_seconds: float,
                             payload: dict[str, Any], *,
                             now: datetime | None = None, **opts: Any
                             ) -> ScheduledJob:
        moment = now or datetime.now(UTC)
        return await self.schedule_once(
            job_id, moment + timedelta(seconds=delay_seconds), payload, **opts)

    async def cancel(self, job_id: str) -> bool:
        return await self._kv.delete(_JOBS_NS, job_id)

    async def set_enabled(self, job_id: str, enabled: bool) -> None:
        job = await self._require(job_id)
        job.enabled = enabled
        await self._save(job)

    async def get(self, job_id: str) -> ScheduledJob | None:
        doc = await self._kv.get(_JOBS_NS, job_id)
        return ScheduledJob.from_dict(doc) if doc else None

    async def jobs(self) -> list[ScheduledJob]:
        out = []
        for key in await self._kv.keys(_JOBS_NS):
            doc = await self._kv.get(_JOBS_NS, key)
            if doc is not None:
                out.append(ScheduledJob.from_dict(doc))
        return out

    # -- the tick ---------------------------------------------------------------

    async def tick(self, *, now: datetime | None = None) -> TickReport:
        """Submit every due, admissible job; defer the rest. Deterministic."""
        moment = now or datetime.now(UTC)
        jobs = {j.job_id: j for j in await self.jobs()}
        submitted: list[str] = []
        deferred: list[tuple[str, str]] = []

        for job in sorted(jobs.values(), key=lambda j: -j.priority):
            if not job.enabled or job.next_run is None:
                continue
            if _parse(job.next_run) > moment:
                continue

            blocked = await self._admission_reason(job, jobs, moment)
            if blocked is not None:
                deferred.append((job.job_id, blocked))
                continue

            try:
                task = await self._queue.enqueue(
                    {**job.payload, "_job_id": job.job_id},
                    capabilities=job.capabilities, priority=job.priority)
            except QueueError as exc:
                deferred.append((job.job_id, f"backpressure: {exc}"))
                continue

            self._record_run(job, task.task_id, moment)
            await self._save(job)
            submitted.append(job.job_id)

        return TickReport(submitted=tuple(submitted), deferred=tuple(deferred))

    async def _admission_reason(self, job: ScheduledJob,
                                jobs: dict[str, ScheduledJob],
                                now: datetime) -> str | None:
        # Dependencies: every predecessor must have last-succeeded.
        for dep_id in job.depends_on:
            dep = jobs.get(dep_id)
            if dep is None or not await self._succeeded(dep):
                return f"waiting on dependency {dep_id!r}"
        # Quota: runs within the rolling window.
        if job.quota_per_window:
            window_start = now - timedelta(seconds=job.quota_window_seconds)
            recent = [r for r in job.recent_runs if _parse(r) >= window_start]
            if len(recent) >= job.quota_per_window:
                return (f"quota reached: {len(recent)}/{job.quota_per_window} "
                        f"per {job.quota_window_seconds}s")
        # Concurrency: in-flight instances of this job.
        if job.max_concurrent:
            active = await self._active_count(job)
            if active >= job.max_concurrent:
                return f"concurrency limit: {active}/{job.max_concurrent} active"
        return None

    async def _succeeded(self, job: ScheduledJob) -> bool:
        if not job.last_task_id:
            return False
        try:
            task = await self._queue.get(job.last_task_id)
        except QueueError:
            return False
        return task.state == TaskState.SUCCEEDED

    async def _active_count(self, job: ScheduledJob) -> int:
        count = 0
        for task_id in job.submitted_tasks:
            try:
                task = await self._queue.get(task_id)
            except QueueError:
                continue
            if task.state in (TaskState.QUEUED, TaskState.CLAIMED):
                count += 1
        return count

    def _record_run(self, job: ScheduledJob, task_id: str,
                    now: datetime) -> None:
        job.last_run = now.isoformat()
        job.last_task_id = task_id
        job.run_count += 1
        window_start = now - timedelta(seconds=job.quota_window_seconds)
        job.recent_runs = (*(r for r in job.recent_runs
                             if _parse(r) >= window_start), now.isoformat())
        # Keep only in-flight-relevant task ids (bounded history).
        job.submitted_tasks = (*job.submitted_tasks[-19:], task_id)
        job.next_run = self._compute_next(job, now)

    def _compute_next(self, job: ScheduledJob, now: datetime) -> str | None:
        if job.trigger_kind == TriggerKind.ONCE:
            job.enabled = False
            return None
        if job.trigger_kind == TriggerKind.INTERVAL:
            return (now + timedelta(seconds=float(job.trigger_value))).isoformat()
        return CronExpression.parse(job.trigger_value).next_after(now).isoformat()

    async def _save(self, job: ScheduledJob) -> None:
        await self._kv.put(_JOBS_NS, job.job_id, job.as_dict())

    async def _require(self, job_id: str) -> ScheduledJob:
        job = await self.get(job_id)
        if job is None:
            raise SchedulerError(f"no job {job_id!r}")
        return job


_JOB_OPT_KEYS = frozenset({
    "capabilities", "priority", "depends_on", "quota_per_window",
    "quota_window_seconds", "max_concurrent", "enabled",
})


def _job_opts(opts: dict[str, Any]) -> dict[str, Any]:
    invalid = set(opts) - _JOB_OPT_KEYS
    if invalid:
        raise SchedulerError(f"unknown job options: {sorted(invalid)}")
    return opts


def _parse(iso: str) -> datetime:
    dt = datetime.fromisoformat(iso)
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)
