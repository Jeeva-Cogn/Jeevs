"""Prime's orchestration engine — delegated execution of an approved plan.

Prime drives the workflow; specialists do the work. The engine schedules
runnable steps in waves (bounded by ``workflow.max_concurrent_steps``),
wraps every attempt in the full OS discipline — governance, hooks, context,
routing, budget, verification, gate — and persists run state before acting
on every transition.

Specialist activation is deliberate and minimal: only executors covering the
plan's task classes are activated, and all are returned to dormancy when the
run ends, success or failure. A plan needing a task class no registered
specialist covers fails at readiness — honestly, naming the gap — because
inventing capability is worse than lacking it.

Retry semantics: only the failed step re-runs. A failed attempt returns the
step to PENDING with its failure recorded (the next attempt sees it via
``output["last_failure"]``); completed steps are never re-executed. Retries
exhausted on a non-optional step fail the run.

Early stop: after every wave the directive's success criteria are checked
against evidence; once all are satisfied, *unstarted* steps are SKIPPED —
Prime stops spending the moment the objective is met. Steps that already
attempted still run to an honest terminal state (their gate or verification
failure must resolve or fail the run) — quality is never skippable by early
stop.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum

from jeevs.config import JeevsConfig
from jeevs.context import ContextOverflowError
from jeevs.events import CoreEvents, Event, EventBus, EventCategory
from jeevs.governance import ActionRequest, PolicyEngine, Verdict
from jeevs.hooks import HookPoint, HookRegistry
from jeevs.metrics import CoreMetrics, MetricsRegistry
from jeevs.prime.assurance import QualityCoordinator, VerificationCoordinator
from jeevs.prime.coordinators import (
    ContextCoordinator,
    RoutingCoordinator,
    TokenCoordinator,
)
from jeevs.prime.escalation import EscalationCoordinator, EscalationKind
from jeevs.prime.planning import ExecutionPlan, StepEstimate
from jeevs.prime.state import Directive, DirectivePhase
from jeevs.routing import NoRouteError, TaskClass
from jeevs.tokens import BudgetExceededError
from jeevs.verification import VerificationResult
from jeevs.workflow import (
    RunStatus,
    RunStore,
    StepExecutor,
    StepState,
    StepStatus,
    WorkflowRun,
)

logger = logging.getLogger("jeevs.prime")


class OrchestrationError(RuntimeError):
    """The run cannot start (readiness failure, e.g. missing specialists)."""


class SpecialistUnavailableError(OrchestrationError):
    """The plan needs task classes no registered specialist covers."""


class SpecialistLifecycle(StrEnum):
    DORMANT = "dormant"
    ACTIVE = "active"


@dataclass(slots=True)
class SpecialistRecord:
    """One registered specialist: a named executor factory with the task

    classes it covers. Dormant until a plan needs it; the factory runs at
    activation so dormant specialists hold no resources."""

    name: str
    task_classes: tuple[TaskClass, ...]
    factory: Callable[[], StepExecutor]
    lifecycle: SpecialistLifecycle = SpecialistLifecycle.DORMANT
    executor: StepExecutor | None = None


class SpecialistRegistry:
    """Registry and lifecycle manager for specialist executors."""

    def __init__(self, bus: EventBus) -> None:
        self._bus = bus
        self._records: list[SpecialistRecord] = []

    def register(
        self, name: str, task_classes: tuple[TaskClass, ...],
        factory: Callable[[], StepExecutor],
    ) -> None:
        if any(record.name == name for record in self._records):
            raise ValueError(f"specialist {name!r} already registered")
        if not task_classes:
            raise ValueError(f"specialist {name!r} declares no task classes")
        self._records.append(SpecialistRecord(name, task_classes, factory))

    def missing_coverage(self, needed: set[TaskClass]) -> list[TaskClass]:
        covered = {tc for record in self._records for tc in record.task_classes}
        return sorted(needed - covered, key=lambda tc: tc.value)

    async def activate_for(self, directive_id: str, needed: set[TaskClass]) -> None:
        """Wake exactly the specialists the plan needs; the rest stay dormant."""
        for record in self._records:
            if record.lifecycle is SpecialistLifecycle.ACTIVE:
                continue
            if not needed & set(record.task_classes):
                continue
            record.executor = record.factory()
            record.lifecycle = SpecialistLifecycle.ACTIVE
            await self._bus.publish(Event(
                CoreEvents.SPECIALIST_ACTIVATED, EventCategory.DIRECTIVE,
                {"specialist": record.name,
                 "task_classes": [tc.value for tc in record.task_classes]},
                source="prime", correlation_id=directive_id,
            ))

    async def deactivate_all(self, directive_id: str) -> None:
        for record in self._records:
            if record.lifecycle is SpecialistLifecycle.ACTIVE:
                record.lifecycle = SpecialistLifecycle.DORMANT
                record.executor = None
                await self._bus.publish(Event(
                    CoreEvents.SPECIALIST_DEACTIVATED, EventCategory.DIRECTIVE,
                    {"specialist": record.name},
                    source="prime", correlation_id=directive_id,
                ))

    def executor_for(self, task_class: TaskClass) -> tuple[str, StepExecutor]:
        for record in self._records:
            if record.lifecycle is SpecialistLifecycle.ACTIVE and (
                task_class in record.task_classes
            ):
                assert record.executor is not None
                return record.name, record.executor
        raise SpecialistUnavailableError(
            f"no active specialist covers task class {task_class.value!r}"
        )

    def active_names(self) -> list[str]:
        return [
            r.name for r in self._records
            if r.lifecycle is SpecialistLifecycle.ACTIVE
        ]


@dataclass(slots=True)
class StepRecord:
    """Per-step execution facts the report needs beyond WorkflowRun state."""

    model_id: str | None = None
    gate_passed: bool | None = None
    verification: list[VerificationResult] = field(default_factory=list)
    failed_models: set[str] = field(default_factory=set)


class OrchestrationEngine:
    """Executes one directive's plan through the OS contracts."""

    def __init__(
        self,
        config: JeevsConfig,
        bus: EventBus,
        hooks: HookRegistry,
        policies: PolicyEngine,
        metrics: MetricsRegistry,
        runs: RunStore,
        tokens: TokenCoordinator,
        context: ContextCoordinator,
        routing: RoutingCoordinator,
        verification: VerificationCoordinator,
        quality: QualityCoordinator,
        escalations: EscalationCoordinator,
        specialists: SpecialistRegistry,
    ) -> None:
        self._config = config
        self._bus = bus
        self._hooks = hooks
        self._policies = policies
        self._metrics = metrics
        self._runs = runs
        self._tokens = tokens
        self._context = context
        self._routing = routing
        self._verification = verification
        self._quality = quality
        self._escalations = escalations
        self._specialists = specialists
        self.step_records: dict[str, dict[str, StepRecord]] = {}  # run_id -> step -> record

    async def execute(self, directive: Directive) -> WorkflowRun:
        """Run the directive's plan to a terminal run state. Raises only for

        readiness failures; execution failures land in the run itself."""
        plan = directive.plan
        assert plan is not None, "execute() requires a planned directive"

        needed = {step.task_class for step in plan.spec.steps}
        missing = self._specialists.missing_coverage(needed)
        if missing:
            raise SpecialistUnavailableError(
                "no registered specialist covers task class(es): "
                + ", ".join(tc.value for tc in missing)
            )

        run = WorkflowRun(spec=plan.spec, correlation_id=directive.directive_id)
        directive.run_id = run.run_id
        self.step_records[run.run_id] = {
            step.step_id: StepRecord() for step in plan.spec.steps
        }
        estimates = {e.step_id: e for e in plan.estimate.steps}

        await self._specialists.activate_for(directive.directive_id, needed)
        run.status = RunStatus.RUNNING
        await self._runs.save(run)
        self._metrics.count(CoreMetrics.WORKFLOW_RUNS_TOTAL)
        await self._emit(directive, CoreEvents.WORKFLOW_STARTED,
                         {"run_id": run.run_id, "steps": len(plan.spec.steps)})

        objective_met = False
        try:
            while True:
                runnable = self._runnable(run)
                if objective_met:
                    # Only attempted-but-unfinished steps remain runnable
                    # (unstarted ones were skipped); drive them to terminal.
                    runnable = [state for state in runnable if state.attempts > 0]
                if not runnable:
                    break
                wave = runnable[: self._config.workflow.max_concurrent_steps]
                await asyncio.gather(*(
                    self._attempt_step(directive, plan, run, state, estimates[state.spec.step_id])
                    for state in wave
                ))
                if self._has_fatal_failure(run):
                    break
                if directive.objective.success_criteria and not objective_met:
                    results = await self._verification.criteria_results(directive)
                    if self._verification.all_satisfied(results):
                        objective_met = True
                        # Early stop skips only *unstarted* work. A step that
                        # already attempted (pending retry after a gate or
                        # verification failure) still owes an honest terminal
                        # state — quality is never skippable by early stop.
                        self._skip_unstarted(run, "success criteria already satisfied")
                        await self._runs.save(run)
        finally:
            await self._specialists.deactivate_all(directive.directive_id)

        self._finalize(run)
        await self._runs.save(run)
        if run.status is RunStatus.SUCCEEDED:
            await self._emit(directive, CoreEvents.WORKFLOW_COMPLETED,
                             {"run_id": run.run_id})
        else:
            self._metrics.count(CoreMetrics.WORKFLOW_FAILURES_TOTAL)
            await self._emit(directive, CoreEvents.WORKFLOW_FAILED,
                             {"run_id": run.run_id, "reason": self._failure_reason(run)})
        return run

    # -- scheduling ---------------------------------------------------------

    def _runnable(self, run: WorkflowRun) -> list[StepState]:
        """Steps whose dependencies are satisfied. A dependency counts as

        satisfied when SUCCEEDED, or when it is optional and terminal
        (skipped/failed optional steps are treated as absent, per the
        workflow contract)."""
        ready: list[StepState] = []
        for state in run.steps.values():
            if state.status not in (StepStatus.PENDING, StepStatus.READY):
                continue
            if all(
                self._dependency_satisfied(run.steps[dep])
                for dep in state.spec.depends_on
            ):
                ready.append(state)
        return ready

    @staticmethod
    def _dependency_satisfied(dep: StepState) -> bool:
        if dep.status is StepStatus.SUCCEEDED:
            return True
        return dep.spec.optional and dep.status in (
            StepStatus.FAILED, StepStatus.SKIPPED, StepStatus.BLOCKED
        )

    @staticmethod
    def _has_fatal_failure(run: WorkflowRun) -> bool:
        return any(
            state.status in (StepStatus.FAILED, StepStatus.BLOCKED)
            and not state.spec.optional
            for state in run.steps.values()
        )

    def _skip_unstarted(self, run: WorkflowRun, reason: str) -> None:
        for state in run.steps.values():
            if state.status in (StepStatus.PENDING, StepStatus.READY) and (
                state.attempts == 0
            ):
                state.status = StepStatus.SKIPPED
                state.output["skipped_reason"] = reason

    def _finalize(self, run: WorkflowRun) -> None:
        # Anything still pending after the loop is unreachable (its
        # dependency chain died) — record that honestly.
        for state in run.steps.values():
            if state.status in (StepStatus.PENDING, StepStatus.READY):
                state.status = StepStatus.SKIPPED
                state.output.setdefault(
                    "skipped_reason", "unreachable: a dependency did not succeed"
                )
        run.status = (
            RunStatus.FAILED if self._has_fatal_failure(run) else RunStatus.SUCCEEDED
        )

    def _failure_reason(self, run: WorkflowRun) -> str:
        parts = [
            f"{s.spec.step_id}: {s.failure_reason}"
            for s in run.steps.values()
            if s.status in (StepStatus.FAILED, StepStatus.BLOCKED) and not s.spec.optional
        ]
        return "; ".join(parts) or "run failed"

    # -- one attempt --------------------------------------------------------

    async def _attempt_step(
        self, directive: Directive, plan: ExecutionPlan, run: WorkflowRun,
        state: StepState, estimate: StepEstimate,
    ) -> None:
        step_id = state.spec.step_id
        record = self.step_records[run.run_id][step_id]
        state.status = StepStatus.RUNNING
        state.attempts += 1
        await self._runs.save(run)
        await self._emit(directive, CoreEvents.STEP_STARTED,
                         {"run_id": run.run_id, "step_id": step_id,
                          "attempt": state.attempts})

        started = time.monotonic()
        try:
            cleared = await self._clear_governance(directive, plan, run, state)
            if not cleared:
                return  # state already set (BLOCKED) and saved

            await self._execute_attempt(directive, run, state, estimate, record)
        except _AttemptFailure as failure:
            await self._register_failure(directive, run, state, str(failure))
        except Exception:
            logger.exception("step %s attempt %d crashed", step_id, state.attempts)
            await self._register_failure(
                directive, run, state,
                f"attempt {state.attempts} crashed; see prime log",
            )
        finally:
            duration = time.monotonic() - started
            self._metrics.observe(CoreMetrics.STEP_DURATION_SECONDS, duration)
            await self._hooks.run(HookPoint.POST_STEP, {
                "step_id": step_id, "status": state.status.value,
                "correlation_id": directive.directive_id,
            })

    async def _clear_governance(
        self, directive: Directive, plan: ExecutionPlan,
        run: WorkflowRun, state: StepState,
    ) -> bool:
        """Policy verdict + PRE_STEP hooks. DENY and hook-block are terminal

        for the step (deterministic — retrying changes nothing); ESCALATE
        parks the directive until the operator settles it."""
        step_id = state.spec.step_id
        risk = plan.step_risk[step_id]
        request = ActionRequest(
            action="workflow.step.execute",
            risk=risk,
            actor=f"specialist:{state.spec.task_class.value}",
            detail={"step_id": step_id, "description": state.spec.description},
            correlation_id=directive.directive_id,
        )
        decision = self._policies.decide(request)

        if decision.verdict is Verdict.DENY:
            self._metrics.count(CoreMetrics.DENIALS_TOTAL)
            await self._emit(directive, CoreEvents.POLICY_DENIED,
                             {"step_id": step_id, "policy": decision.policy,
                              "reason": decision.reason},
                             category=EventCategory.GOVERNANCE)
            state.status = StepStatus.BLOCKED
            state.failure_reason = f"denied by {decision.policy}: {decision.reason}"
            await self._runs.save(run)
            return False

        if decision.verdict is Verdict.ESCALATE:
            await self._emit(directive, CoreEvents.POLICY_ESCALATED,
                             {"step_id": step_id, "policy": decision.policy},
                             category=EventCategory.GOVERNANCE)
            escalation = await self._escalations.raise_escalation(
                directive, EscalationKind.GOVERNANCE_ACTION,
                f"step {step_id!r} ({risk.name} risk) requires approval: "
                f"{state.spec.description}",
                {"step_id": step_id, "risk": risk.name, "policy": decision.policy},
            )
            directive.advance(DirectivePhase.ESCALATED,
                              f"governance escalation on step {step_id}")
            approved = await self._escalations.wait(escalation)
            directive.advance(DirectivePhase.EXECUTING,
                              f"escalation {'approved' if approved else 'refused'} "
                              f"by {escalation.resolver}")
            if not approved:
                state.status = StepStatus.BLOCKED
                state.failure_reason = (
                    "operator refused escalation: "
                    f"{escalation.resolution_note or 'no reason given'}"
                )
                await self._runs.save(run)
                return False

        chain = await self._hooks.run(HookPoint.PRE_STEP, {
            "step_id": step_id, "risk": risk.name,
            "actor": request.actor, "correlation_id": directive.directive_id,
        })
        if not chain.allowed:
            state.status = StepStatus.BLOCKED
            state.failure_reason = (
                f"blocked at PRE_STEP by {chain.blocked_by}: {chain.reason}"
            )
            await self._runs.save(run)
            return False
        return True

    async def _execute_attempt(
        self, directive: Directive, run: WorkflowRun, state: StepState,
        estimate: StepEstimate, record: StepRecord,
    ) -> None:
        step_id = state.spec.step_id

        # Budget admission: escalate for extension rather than silently fail.
        if not self._tokens.affordable(directive.directive_id, estimate):
            approved = await self._request_budget_extension(directive, state, estimate)
            if not approved:
                raise _AttemptFailure(
                    f"budget cannot afford estimated {estimate.total_tokens} tokens "
                    "and the operator declined an extension"
                )

        remaining = self._tokens.remaining(directive.directive_id)
        envelope = self._context.envelope(estimate, remaining)
        try:
            assembled = await self._context.assemble_for_step(
                directive, state.spec.task_class,
                self._describe_attempt(state), envelope,
            )
        except ContextOverflowError as exc:
            raise _AttemptFailure(f"context assembly failed: {exc}") from exc

        try:
            decision = await self._routing.route_step(
                directive.directive_id, step_id, state.spec.task_class,
                assembled.total_tokens, remaining, estimate.output_tokens,
                frozenset(record.failed_models),
            )
        except NoRouteError as exc:
            raise _AttemptFailure(f"unroutable: {exc}") from exc
        record.model_id = decision.model.model_id

        executor_name, executor = self._specialists.executor_for(state.spec.task_class)
        state.output["assigned_model"] = decision.model.model_id
        state.output["assigned_specialist"] = executor_name
        try:
            async with asyncio.timeout(self._config.workflow.step_timeout_seconds):
                output = await executor.execute(run, state)
        except TimeoutError:
            record.failed_models.add(decision.model.model_id)
            raise _AttemptFailure(
                f"timed out after {self._config.workflow.step_timeout_seconds}s "
                f"on {decision.model.model_id}"
            ) from None
        except Exception as exc:
            record.failed_models.add(decision.model.model_id)
            raise _AttemptFailure(f"specialist {executor_name} failed: {exc}") from exc

        # Charge actual usage; a specialist that reports none is charged its
        # estimate — spend is never invisible, at worst conservative.
        usage = output.get("usage") if isinstance(output, dict) else None
        if isinstance(usage, dict):
            input_tokens = int(usage.get("input_tokens", 0))
            output_tokens = int(usage.get("output_tokens", 0))
        else:
            input_tokens, output_tokens = estimate.context_tokens, estimate.output_tokens
        try:
            await self._tokens.charge_step(
                directive.directive_id, step_id, decision.model.model_id,
                input_tokens, output_tokens, purpose=f"step:{step_id}",
            )
        except BudgetExceededError as exc:
            raise _AttemptFailure(f"budget exhausted recording spend: {exc}") from exc

        # Claims -> evidence -> gate.
        claims = list(output.get("claims", [])) if isinstance(output, dict) else []
        results = await self._verification.verify_claims(
            directive, run.run_id, step_id, claims
        )
        record.verification = results
        rejected = [
            r.claim.statement for r in results if not self._verification.accepted(r)
        ]
        if rejected:
            raise _AttemptFailure(
                "unverified claims: " + "; ".join(rejected)
            )

        report = await self._quality.evaluate_step(
            directive, step_id, state.spec.gate, results
        )
        if report is not None:
            record.gate_passed = report.passed
            if not report.passed:
                state.output["last_gate_findings"] = [
                    f"{f.criterion}: {f.message}" for f in report.blocking_findings
                ]
                raise _AttemptFailure(self._quality.failure_summary(report))

        state.status = StepStatus.SUCCEEDED
        if isinstance(output, dict):
            state.output.update(output)
        state.failure_reason = ""
        await self._runs.save(run)
        await self._emit(directive, CoreEvents.STEP_COMPLETED,
                         {"run_id": run.run_id, "step_id": step_id,
                          "attempts": state.attempts})

    async def _request_budget_extension(
        self, directive: Directive, state: StepState, estimate: StepEstimate
    ) -> bool:
        shortfall = estimate.total_tokens - self._tokens.remaining(directive.directive_id)
        escalation = await self._escalations.raise_escalation(
            directive, EscalationKind.BUDGET_EXTENSION,
            f"step {state.spec.step_id!r} needs ~{estimate.total_tokens} tokens; "
            f"budget is short by {shortfall}",
            {"step_id": state.spec.step_id, "shortfall": shortfall},
        )
        directive.advance(DirectivePhase.ESCALATED, "budget extension requested")
        approved = await self._escalations.wait(escalation)
        directive.advance(DirectivePhase.EXECUTING,
                          f"budget escalation settled by {escalation.resolver}")
        if approved:
            self._tokens.extend(directive.directive_id, shortfall)
        return approved

    async def _register_failure(
        self, directive: Directive, run: WorkflowRun, state: StepState, reason: str
    ) -> None:
        state.failure_reason = reason
        state.output["last_failure"] = reason
        if state.attempts > state.spec.max_retries:
            state.status = StepStatus.FAILED
            await self._emit(directive, CoreEvents.STEP_FAILED,
                             {"run_id": run.run_id, "step_id": state.spec.step_id,
                              "attempts": state.attempts, "reason": reason})
        else:
            state.status = StepStatus.PENDING  # retry: only this step re-runs
            self._metrics.count(CoreMetrics.STEP_RETRIES_TOTAL)
        await self._runs.save(run)

    def _describe_attempt(self, state: StepState) -> str:
        description = state.spec.description
        last_failure = state.output.get("last_failure")
        if last_failure:
            description += f"\nPrevious attempt failed: {last_failure}"
        findings = state.output.get("last_gate_findings")
        if findings:
            description += "\nGate findings to address: " + "; ".join(findings)
        return description

    async def _emit(
        self, directive: Directive, name: str, payload: dict[str, object],
        category: EventCategory = EventCategory.WORKFLOW,
    ) -> None:
        await self._bus.publish(Event(
            name, category, dict(payload),
            source="prime", correlation_id=directive.directive_id,
        ))


class _AttemptFailure(RuntimeError):
    """Internal control flow: this attempt failed with a recorded reason."""
