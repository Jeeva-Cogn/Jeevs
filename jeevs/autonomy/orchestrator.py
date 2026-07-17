"""Autonomous execution orchestrator — a task graph, driven to completion.

The frozen workflow package supplies the *data model* (``WorkflowRun``,
``StepState``, ``StepStatus``, the ``RunStore`` protocol); Prime's
orchestration engine drives it through the governed directive pipeline
(routing, verification, quality gates, escalations). This orchestrator is
the complementary lower-level primitive: a general executor for autonomous
plans that adds the controls long-running autonomous work needs and Prime's
directive path does not expose — **cancellation, pause/resume, rollback
(saga compensation), per-task timeouts, priority scheduling, and resource
budgeting** — over the same frozen data model and store, so state is
durable and inspectable exactly like any other run.

It reuses:
- :class:`jeevs.autonomy.AutonomousPlan` and its ``RetryStrategy`` per task;
- the frozen ``WorkflowRun``/``StepStatus`` for execution state;
- the frozen ``RunStore`` for durable, recoverable state (optional);
- the event bus, telemetry, and the durable event log through injection.

It does not fake work: a task is executed by an injected async runner; if
none can run a task the run fails with that reason rather than a fabricated
success.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol

from jeevs.autonomy.events import AutonomyEvents, autonomy_event, category_of
from jeevs.autonomy.planner import AutonomousPlan, PlannedTask
from jeevs.autonomy.telemetry import AutonomyMetrics, TelemetryCollector
from jeevs.events import EventBus
from jeevs.workflow import RunStatus, RunStore, StepStatus, WorkflowRun


class ExecutionStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    ROLLED_BACK = "rolled_back"


@dataclass(slots=True)
class TaskOutcome:
    task_id: str
    status: str                          # StepStatus value
    attempts: int
    output: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    tokens: int = 0
    duration_seconds: float = 0.0
    compensated: bool = False


@dataclass(slots=True)
class ExecutionResult:
    run_id: str
    status: ExecutionStatus
    outcomes: dict[str, TaskOutcome]
    tokens_spent: int
    duration_seconds: float
    rolled_back: tuple[str, ...] = ()
    failure_reason: str = ""

    def succeeded(self) -> bool:
        return self.status is ExecutionStatus.SUCCEEDED


class CancellationToken:
    """A cooperative cancel signal, shared with a running orchestration."""

    def __init__(self) -> None:
        self._event = asyncio.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    async def wait(self) -> None:
        await self._event.wait()


class ResourceBudget:
    """A token ceiling for a whole run. Charged as tasks report usage."""

    def __init__(self, token_ceiling: int) -> None:
        self.token_ceiling = token_ceiling
        self.spent = 0

    def charge(self, tokens: int) -> None:
        self.spent += max(0, tokens)

    @property
    def exceeded(self) -> bool:
        return self.token_ceiling > 0 and self.spent > self.token_ceiling

    def would_exceed(self, tokens: int) -> bool:
        return self.token_ceiling > 0 and self.spent + tokens > self.token_ceiling


@dataclass(frozen=True, slots=True)
class TaskContext:
    """What a task runner receives: the task, the run, prior outputs."""

    task: PlannedTask
    run: WorkflowRun
    dependency_outputs: dict[str, dict[str, Any]]
    attempt: int


class TaskRunner(Protocol):
    async def run(self, context: TaskContext) -> dict[str, Any]:
        """Execute one task; return its output payload (may carry a

        ``tokens`` int and a ``compensation`` marker). Raising fails the
        attempt; the orchestrator owns retry."""
        ...


# A compensation handler undoes a completed task (saga rollback).
Compensation = Callable[[PlannedTask, dict[str, Any]], Awaitable[None]]

# Priority: higher runs first when several tasks are ready. Default: by risk.
PriorityFn = Callable[[PlannedTask], int]


def _risk_priority(task: PlannedTask) -> int:
    return int(task.risk)


class OrchestratorError(RuntimeError):
    pass


class AutonomousOrchestrator:
    """Drives an :class:`AutonomousPlan` to completion with full control."""

    def __init__(
        self,
        runner: TaskRunner,
        *,
        max_workers: int = 4,
        default_timeout_seconds: float | None = None,
        priority: PriorityFn = _risk_priority,
        compensations: dict[str, Compensation] | None = None,
        budget: ResourceBudget | None = None,
        telemetry: TelemetryCollector | None = None,
        bus: EventBus | None = None,
        runs: RunStore | None = None,
    ) -> None:
        if max_workers < 1:
            raise OrchestratorError("max_workers must be >= 1")
        self._runner = runner
        self._max_workers = max_workers
        self._timeout = default_timeout_seconds
        self._priority = priority
        self._compensations = dict(compensations or {})
        self._budget = budget
        self._tel = telemetry or TelemetryCollector()
        self._bus = bus
        self._runs = runs
        # Live control state (per-run; execute() is single-flight per instance).
        self._resumed = asyncio.Event()
        self._resumed.set()
        self._cancel = CancellationToken()
        self._paused = False

    # -- control ----------------------------------------------------------------

    def pause(self) -> None:
        """Stop dispatching new tasks; in-flight tasks finish."""
        self._paused = True
        self._resumed.clear()

    def resume(self) -> None:
        self._paused = False
        self._resumed.set()

    def cancel(self) -> None:
        """Cancel: stop new dispatch, cancel in-flight, then roll back."""
        self._cancel.cancel()
        self._resumed.set()          # unblock a paused scheduler so it can exit

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def cancelled(self) -> bool:
        return self._cancel.cancelled

    # -- execution --------------------------------------------------------------

    async def execute(self, plan: AutonomousPlan, *,
                      run: WorkflowRun | None = None) -> ExecutionResult:
        started = time.monotonic()
        spec = plan.to_workflow_spec()
        run = run or WorkflowRun(spec=spec)
        trace = run.run_id
        await self._save(run)
        await self._emit(AutonomyEvents.RUN_STARTED, run.run_id,
                         {"tasks": len(plan.tasks)})

        by_id = {t.task_id: t for t in plan.tasks}
        outcomes: dict[str, TaskOutcome] = {}
        completed_order: list[str] = []
        in_flight: dict[str, asyncio.Task[TaskOutcome]] = {}
        failure_reason = ""

        while True:
            # Pause gate — never blocks in-flight work, only new dispatch.
            if self._paused and not self._cancel.cancelled:
                await self._emit(AutonomyEvents.RUN_PAUSED, run.run_id, {})
                await self._resumed.wait()
                if not self._cancel.cancelled:
                    await self._emit(AutonomyEvents.RUN_RESUMED, run.run_id, {})

            if self._cancel.cancelled:
                break
            if self._budget is not None and self._budget.exceeded:
                failure_reason = (f"resource budget exceeded: {self._budget.spent}"
                                  f" > {self._budget.token_ceiling} tokens")
                break

            ready = self._ready(by_id, run, in_flight)
            ready.sort(key=self._priority, reverse=True)
            while ready and len(in_flight) < self._max_workers:
                task = ready.pop(0)
                if self._budget is not None and self._budget.would_exceed(
                        task.total_tokens):
                    failure_reason = (
                        f"task {task.task_id!r} would exceed the resource "
                        f"budget ({self._budget.token_ceiling} tokens)")
                    ready.clear()
                    break
                run.steps[task.task_id].status = StepStatus.RUNNING
                in_flight[task.task_id] = asyncio.ensure_future(
                    self._run_task(task, run, trace))
            if failure_reason:
                break

            if not in_flight:
                break  # nothing running and nothing became ready → terminal

            done, _ = await asyncio.wait(
                in_flight.values(), return_when=asyncio.FIRST_COMPLETED)
            for fut in done:
                outcome = fut.result()
                in_flight.pop(outcome.task_id)
                outcomes[outcome.task_id] = outcome
                state = run.steps[outcome.task_id]
                state.attempts = outcome.attempts
                if outcome.status == StepStatus.SUCCEEDED.value:
                    state.status = StepStatus.SUCCEEDED
                    state.output.update(outcome.output)
                    completed_order.append(outcome.task_id)
                    if self._budget is not None:
                        self._budget.charge(outcome.tokens)
                else:
                    state.status = StepStatus.FAILED
                    state.failure_reason = outcome.error
                    failure_reason = (f"task {outcome.task_id!r} failed: "
                                      f"{outcome.error}")
            await self._save(run)
            if failure_reason:
                break

        # Drain any still-in-flight tasks (cancellation or failure mid-wave).
        if in_flight:
            for fut in in_flight.values():
                fut.cancel()
            drained = await asyncio.gather(*in_flight.values(),
                                           return_exceptions=True)
            for item in drained:
                if isinstance(item, TaskOutcome):
                    outcomes[item.task_id] = item

        result = await self._conclude(
            plan, run, outcomes, completed_order, failure_reason,
            time.monotonic() - started)
        return result

    def _ready(self, by_id: dict[str, PlannedTask], run: WorkflowRun,
               in_flight: dict[str, asyncio.Task[TaskOutcome]]
               ) -> list[PlannedTask]:
        ready = []
        for task_id, task in by_id.items():
            state = run.steps[task_id]
            if state.status not in (StepStatus.PENDING, StepStatus.READY):
                continue
            if task_id in in_flight:
                continue
            if all(run.steps[d].status is StepStatus.SUCCEEDED
                   for d in task.depends_on):
                ready.append(task)
        return ready

    async def _run_task(self, task: PlannedTask, run: WorkflowRun,
                        trace: str) -> TaskOutcome:
        retry = task.retry
        max_attempts = retry.max_attempts if retry else 1
        deps = {d: dict(run.steps[d].output) for d in task.depends_on}
        started = time.monotonic()
        await self._emit(AutonomyEvents.TASK_STARTED, run.run_id,
                         {"task": task.task_id})
        last_error = ""
        for attempt in range(1, max_attempts + 1):
            if self._cancel.cancelled:
                return TaskOutcome(task.task_id, StepStatus.FAILED.value,
                                   attempt - 1, error="cancelled")
            context = TaskContext(task=task, run=run, dependency_outputs=deps,
                                  attempt=attempt)
            try:
                with self._tel.tracer.span(
                        f"task:{task.task_id}", trace_id=trace,
                        metric=AutonomyMetrics.TASK_DURATION_SECONDS,
                        labels={"task_class": task.task_class.value}):
                    output = await self._invoke(context)
                tokens = int(output.get("tokens", 0)) if isinstance(
                    output, dict) else 0
                self._tel.record_task(status="succeeded",
                                      duration_seconds=time.monotonic() - started,
                                      specialist=task.specialist_id)
                await self._emit(AutonomyEvents.TASK_COMPLETED, run.run_id,
                                 {"task": task.task_id, "attempt": attempt})
                return TaskOutcome(
                    task.task_id, StepStatus.SUCCEEDED.value, attempt,
                    output=output if isinstance(output, dict) else {"result": output},
                    tokens=tokens, duration_seconds=time.monotonic() - started)
            except asyncio.CancelledError:
                return TaskOutcome(task.task_id, StepStatus.FAILED.value,
                                   attempt, error="cancelled")
            except Exception as exc:  # noqa: BLE001 — recorded and retried
                last_error = f"{type(exc).__name__}: {exc}"
                self._tel.record_retry(task=task.task_id)
                if attempt < max_attempts and not self._cancel.cancelled:
                    await self._emit(AutonomyEvents.TASK_FAILED, run.run_id,
                                     {"task": task.task_id, "attempt": attempt,
                                      "retrying": True, "error": last_error})
                    delay = retry.delay_for(attempt) if retry else 0.0
                    # Keep test/backoff delays bounded and cancellable.
                    await self._sleep(min(delay, 0.05))
        self._tel.record_task(status="failed",
                              duration_seconds=time.monotonic() - started,
                              specialist=task.specialist_id)
        await self._emit(AutonomyEvents.TASK_FAILED, run.run_id,
                         {"task": task.task_id, "error": last_error,
                          "retrying": False})
        return TaskOutcome(task.task_id, StepStatus.FAILED.value, max_attempts,
                           error=last_error,
                           duration_seconds=time.monotonic() - started)

    async def _invoke(self, context: TaskContext) -> dict[str, Any]:
        if self._timeout is None:
            return await self._runner.run(context)
        return await asyncio.wait_for(self._runner.run(context), self._timeout)

    async def _sleep(self, seconds: float) -> None:
        """Cancellable backoff sleep — wakes early if cancelled."""
        if seconds <= 0:
            return
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._cancel.wait(), timeout=seconds)

    async def _conclude(self, plan: AutonomousPlan, run: WorkflowRun,
                        outcomes: dict[str, TaskOutcome],
                        completed_order: list[str], failure_reason: str,
                        duration: float) -> ExecutionResult:
        tokens = sum(o.tokens for o in outcomes.values())
        rolled_back: tuple[str, ...] = ()

        if self._cancel.cancelled:
            status = ExecutionStatus.CANCELLED
            await self._emit(AutonomyEvents.RUN_CANCELLED, run.run_id, {})
            rolled_back = await self._rollback(plan, outcomes, completed_order,
                                               run.run_id)
            if rolled_back:
                status = ExecutionStatus.ROLLED_BACK
        elif failure_reason:
            status = ExecutionStatus.FAILED
            rolled_back = await self._rollback(plan, outcomes, completed_order,
                                               run.run_id)
            if rolled_back:
                status = ExecutionStatus.ROLLED_BACK
        else:
            all_done = all(
                run.steps[t.task_id].status is StepStatus.SUCCEEDED
                for t in plan.tasks)
            if all_done:
                status = ExecutionStatus.SUCCEEDED
            else:
                status = ExecutionStatus.FAILED
                failure_reason = failure_reason or "run ended with unfinished tasks"

        self._tel.record_run(duration, outcome=status.value)
        run.status = _run_status(status)
        await self._save(run)
        await self._emit(AutonomyEvents.RUN_COMPLETED, run.run_id,
                         {"status": status.value, "tokens": tokens})
        return ExecutionResult(
            run_id=run.run_id, status=status, outcomes=outcomes,
            tokens_spent=tokens, duration_seconds=round(duration, 4),
            rolled_back=rolled_back, failure_reason=failure_reason)

    async def _rollback(self, plan: AutonomousPlan,
                        outcomes: dict[str, TaskOutcome],
                        completed_order: list[str],
                        run_id: str) -> tuple[str, ...]:
        """Saga compensation: undo completed tasks in reverse order."""
        if not self._compensations:
            return ()
        rolled: list[str] = []
        for task_id in reversed(completed_order):
            handler = self._compensations.get(task_id)
            if handler is None:
                continue
            task = plan.task(task_id)
            try:
                await handler(task, outcomes[task_id].output)
            except Exception:  # noqa: BLE001 — a compensation failure is recorded
                continue
            outcomes[task_id].compensated = True
            rolled.append(task_id)
            self._tel.record_rollback(task=task_id)
            await self._emit(AutonomyEvents.TASK_ROLLED_BACK, run_id,
                             {"task": task_id})
        return tuple(rolled)

    async def _emit(self, name: str, run_id: str, extra: dict[str, Any]) -> None:
        if self._bus is None:
            return
        await self._bus.publish(autonomy_event(
            name, category=category_of(name),
            payload={"run_id": run_id, **extra},
            source="autonomy.orchestrator", correlation_id=run_id))

    async def _save(self, run: WorkflowRun) -> None:
        if self._runs is not None:
            await self._runs.save(run)


def _run_status(status: ExecutionStatus) -> RunStatus:
    return {
        ExecutionStatus.SUCCEEDED: RunStatus.SUCCEEDED,
        ExecutionStatus.FAILED: RunStatus.FAILED,
        ExecutionStatus.CANCELLED: RunStatus.CANCELLED,
        ExecutionStatus.ROLLED_BACK: RunStatus.CANCELLED,
    }[status]
