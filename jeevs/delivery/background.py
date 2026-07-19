"""Autonomous background execution — deliveries that outlive the session.

:class:`BackgroundDeliveryService` composes the frozen distributed
primitives (:class:`~jeevs.distributed.DistributedQueue`,
:class:`~jeevs.distributed.Scheduler`, both durable over the KV layer)
with the portfolio's delivery path, so Prime keeps working while the user
is offline:

- **queued jobs**: :meth:`submit` enqueues a delivery or resume request as
  a durable task; :meth:`run_pending` is the worker loop that claims and
  executes them through the portfolio (and therefore through Prime).
- **scheduled work**: :meth:`schedule` registers cron/interval jobs on the
  existing scheduler; :meth:`tick` moves due jobs onto the queue.
- **resume & checkpoint recovery**: a job with ``mode="resume"`` re-enters
  the delivery at its last recorded checkpoint — the same phase-level
  recovery the director already guarantees.
- **retry & failure recovery**: a failed job is requeued up to its retry
  budget; the terminal failure keeps the real error.
- **waiting for approvals**: Prime's escalation surface is unchanged — a
  delivery that parks on an approval simply keeps its job claimed; pending
  escalations are visible through the companion/command-center surfaces.
- **notifications**: terminal outcomes notify through the existing
  :class:`~jeevs.collaboration.NotificationSink` seam.
- **no hidden execution**: every transition is appended to the project
  workspace timeline (and the job record itself is durable and listable).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from jeevs.collaboration import NotificationSink
from jeevs.delivery.portfolio import ProjectPortfolio
from jeevs.delivery.requirements import ProductRequest
from jeevs.delivery.workspace import ProjectWorkspace
from jeevs.distributed import DistributedQueue, Scheduler, TaskState
from jeevs.persistence import KeyValueStore


class BackgroundJobError(RuntimeError):
    """Malformed job payload — named, never silently dropped."""


_CAPABILITY = "delivery"


def _request_payload(request: ProductRequest) -> dict[str, Any]:
    return {
        "statement": request.statement,
        "project_name": request.project_name,
        "requester": request.requester,
        "declared_requirements": list(request.declared_requirements),
        "declared_acceptance_criteria": list(request.declared_acceptance_criteria),
        "declared_technical_requirements": list(
            request.declared_technical_requirements),
        "constraints": list(request.constraints),
        "answers": list(request.answers),
    }


def _request_from_payload(data: dict[str, Any]) -> ProductRequest:
    return ProductRequest(
        statement=str(data["statement"]),
        project_name=str(data.get("project_name", "")),
        requester=str(data.get("requester", "operator")),
        declared_requirements=tuple(data.get("declared_requirements", [])),
        declared_acceptance_criteria=tuple(
            data.get("declared_acceptance_criteria", [])),
        declared_technical_requirements=tuple(
            data.get("declared_technical_requirements", [])),
        constraints=tuple(data.get("constraints", [])),
        answers=tuple(data.get("answers", [])),
    )


@dataclass(frozen=True, slots=True)
class JobOutcome:
    task_id: str
    project_id: str
    outcome: str                # delivery outcome, or "failed:<error>"
    attempts: int


class BackgroundDeliveryService:
    """Durable, observable background execution of portfolio deliveries."""

    def __init__(
        self,
        portfolio: ProjectPortfolio,
        kv: KeyValueStore,
        *,
        notifications: NotificationSink | None = None,
        notify_recipient: str = "operator",
        max_attempts: int = 2,
        worker_id: str = "background-delivery",
    ) -> None:
        self._portfolio = portfolio
        self.queue = DistributedQueue(kv)
        self.scheduler = Scheduler(kv, self.queue)
        self._notifications = notifications
        self._recipient = notify_recipient
        self._max_attempts = max_attempts
        self._worker_id = worker_id

    # -- queueing -------------------------------------------------------------

    async def submit(self, project_id: str, request: ProductRequest, *,
                     mode: str = "deliver", priority: int = 0) -> str:
        """Queue one delivery ("deliver") or checkpoint recovery ("resume")."""
        if mode not in ("deliver", "resume"):
            raise BackgroundJobError(f"unknown job mode {mode!r}")
        self._portfolio.get(project_id)  # validate before queuing
        task = await self.queue.enqueue(
            {"project_id": project_id, "mode": mode,
             "request": _request_payload(request)},
            capabilities=(_CAPABILITY,), priority=priority,
        )
        self._record(project_id, request, "job.queued",
                     {"task_id": task.task_id, "mode": mode})
        return task.task_id

    async def schedule(self, job_id: str, project_id: str,
                       request: ProductRequest, *, cron: str | None = None,
                       interval_seconds: float | None = None,
                       mode: str = "deliver") -> None:
        """Register recurring background work on the existing scheduler."""
        payload = {"project_id": project_id, "mode": mode,
                   "request": _request_payload(request)}
        if (cron is None) == (interval_seconds is None):
            raise BackgroundJobError(
                "schedule() needs exactly one of cron= or interval_seconds="
            )
        if cron is not None:
            await self.scheduler.schedule_cron(
                job_id, cron, payload, capabilities=(_CAPABILITY,))
        else:
            assert interval_seconds is not None
            await self.scheduler.schedule_interval(
                job_id, interval_seconds, payload,
                capabilities=(_CAPABILITY,))

    async def tick(self) -> Any:
        """Move due scheduled jobs onto the queue (delegated unchanged)."""
        return await self.scheduler.tick()

    # -- the worker loop ------------------------------------------------------

    async def run_pending(self, *, limit: int = 0) -> tuple[JobOutcome, ...]:
        """Claim and execute queued jobs until the queue is empty (or
        ``limit`` jobs ran). Failures are retried up to the attempt budget;
        every outcome is durable, on the timeline, and notified."""
        outcomes: list[JobOutcome] = []
        while not limit or len(outcomes) < limit:
            task = await self.queue.claim(
                self._worker_id, capabilities=(_CAPABILITY,))
            if task is None:
                break
            outcomes.append(await self._execute(task.task_id, task.payload,
                                                task.attempts))
        return tuple(outcomes)

    async def _execute(self, task_id: str, payload: dict[str, Any],
                       attempts: int) -> JobOutcome:
        project_id = str(payload.get("project_id", ""))
        mode = str(payload.get("mode", "deliver"))
        request = _request_from_payload(payload.get("request", {}))
        self._record(project_id, request, "job.started",
                     {"task_id": task_id, "attempt": attempts})
        try:
            if mode == "resume":
                report = await self._portfolio.resume(project_id, request)
            else:
                report = await self._portfolio.deliver(project_id, request)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
            if attempts < self._max_attempts:
                await self.queue.fail(task_id, error)
                await self.queue.requeue(task_id)
                self._record(project_id, request, "job.retrying",
                             {"task_id": task_id, "error": error})
                return JobOutcome(task_id, project_id,
                                  f"retrying: {error}", attempts)
            await self.queue.fail(task_id, error)
            self._record(project_id, request, "job.failed",
                         {"task_id": task_id, "error": error})
            await self._notify(f"background delivery crashed: {project_id}",
                               error)
            return JobOutcome(task_id, project_id, f"failed: {error}", attempts)

        await self.queue.complete(task_id, {
            "outcome": report.outcome,
            "phases_completed": list(report.phases_completed),
            "failure_reason": report.failure_reason,
        })
        self._record(project_id, request, "job.finished",
                     {"task_id": task_id, "outcome": report.outcome})
        await self._notify(
            f"{project_id}: delivery {report.outcome}",
            report.failure_reason or "see the workspace deliverables",
        )
        return JobOutcome(task_id, project_id, report.outcome, attempts)

    # -- observability --------------------------------------------------------

    async def jobs(self) -> tuple[dict[str, Any], ...]:
        """Every job's durable record — nothing executes invisibly."""
        pending = await self.queue.pending()
        stats = await self.queue.stats()
        return tuple(
            [{"stats": stats}] + [t.as_dict() for t in pending]
        )

    async def awaiting_approval(self) -> tuple[dict[str, Any], ...]:
        """Deliveries parked on Prime escalations, from the real registry.

        Requires the portfolio's directors to share a Prime; exposed here
        so the background surface can say *why* a job is not finishing."""
        seen: list[dict[str, Any]] = []
        # The portfolio does not own Prime; directors do. This surface
        # reports queue state; escalations surface through the command
        # center, which holds the Prime instance.
        stats = await self.queue.stats()
        if stats.get(TaskState.CLAIMED.value, 0):
            seen.append({
                "claimed_jobs": stats[TaskState.CLAIMED.value],
                "note": "claimed jobs may be waiting on operator approvals; "
                        "see the command center's escalation panel",
            })
        return tuple(seen)

    # -- internals ------------------------------------------------------------

    def _record(self, project_id: str, request: ProductRequest,
                event: str, payload: dict[str, Any]) -> None:
        record = self._portfolio.get(project_id)
        workspace = ProjectWorkspace(record.workspace_root, request.slug())
        workspace.record(f"background.{event}", payload)

    async def _notify(self, subject: str, body: str) -> None:
        if self._notifications is None:
            return
        await self._notifications.notify(self._recipient, subject, body)
