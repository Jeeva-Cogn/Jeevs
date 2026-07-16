"""Prime's runtime — the Executive Engineering Director as a managed subsystem.

:class:`Prime` implements the OS :class:`~jeevs.kernel.Subsystem` contract
(name ``"prime"``, booting last) and owns the directive pipeline:

    receive → assess → (clarify) → plan → (approve) → execute → verify
    → report → done

Prime is wired to every engine exclusively through its coordinators, and its
conduct rules are installed into governance and the hook registry at
``start()`` — from the first accepted objective, Prime is structurally unable
to implement anything itself.

:class:`PrimeServices` is the explicit dependency bundle. ``standard()``
builds the in-process reference stack (the same primitives the Phase 1 smoke
checks exercise); a kernel-managed deployment constructs the bundle from its
booted subsystems instead. Either way, Prime holds no globals.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from jeevs.config import JeevsConfig, load_config
from jeevs.context import ContextAssembler, ContextSource
from jeevs.events import CoreEvents, Event, EventBus, EventCategory
from jeevs.governance import EscalationThresholdPolicy, PolicyEngine, RiskLevel
from jeevs.hooks import HookPoint, HookRegistry
from jeevs.kernel import HealthReport, HealthStatus
from jeevs.memory import InMemoryMemoryStore, MemoryStore
from jeevs.metrics import MetricsRegistry
from jeevs.prime.advisor import Advisor, AdvisorError, StructuredAdvisor
from jeevs.prime.assurance import (
    QualityCoordinator,
    VerificationCoordinator,
    blocking_severity_from_config,
)
from jeevs.prime.conduct import PrimeConductPolicy, prime_tool_guard
from jeevs.prime.coordinators import (
    ContextCoordinator,
    DirectivePinsSource,
    MemoryCoordinator,
    RoutingCoordinator,
    TokenCoordinator,
)
from jeevs.prime.decision import DecisionEngine, DecisionSignals
from jeevs.prime.escalation import Escalation, EscalationCoordinator, EscalationKind
from jeevs.prime.orchestration import (
    OrchestrationEngine,
    OrchestrationError,
    SpecialistRegistry,
)
from jeevs.prime.planning import PlanningEngine, PlanningError
from jeevs.prime.reporting import (
    DirectiveOutcome,
    EngineeringReport,
    ReportBuilder,
)
from jeevs.prime.state import Directive, DirectivePhase
from jeevs.prime.intent import Objective
from jeevs.quality import GateRegistry
from jeevs.routing import ModelRouter
from jeevs.tokens import TokenBudget, TokenLedger
from jeevs.verification import VerificationResult, VerifierRegistry
from jeevs.workflow import InMemoryRunStore, RunStore, WorkflowRun

logger = logging.getLogger("jeevs.prime")

_HOOK_OWNER = "prime-conduct"


class PrimeBusyError(RuntimeError):
    """max_active_directives reached; submissions are refused, not queued."""


class PrimeNotStartedError(RuntimeError):
    """handle() called before start() — the conduct rules must be installed

    before Prime accepts any objective."""


@dataclass(slots=True)
class PrimeServices:
    """Everything Prime depends on, injected explicitly."""

    config: JeevsConfig
    bus: EventBus
    hooks: HookRegistry
    policies: PolicyEngine
    ledger: TokenLedger
    assembler: ContextAssembler
    router: ModelRouter
    gates: GateRegistry
    verifiers: VerifierRegistry
    memory: MemoryStore
    runs: RunStore
    metrics: MetricsRegistry
    # Additional context sources (e.g. the knowledge index when Phase 3
    # lands) registered on the assembler at Prime start.
    extra_context_sources: tuple[ContextSource, ...] = field(default=())

    @classmethod
    def standard(cls, config: JeevsConfig | None = None) -> PrimeServices:
        """The in-process reference stack with the governance baseline."""
        cfg = config or load_config()
        threshold = RiskLevel[cfg.governance.escalation_threshold.upper()]
        return cls(
            config=cfg,
            bus=EventBus(),
            hooks=HookRegistry(),
            policies=PolicyEngine([EscalationThresholdPolicy(threshold)]),
            ledger=TokenLedger(),
            assembler=ContextAssembler(min_relevance=cfg.context.min_relevance),
            router=ModelRouter(max_fallback_depth=cfg.routing.max_fallback_depth),
            gates=GateRegistry(),
            verifiers=VerifierRegistry(),
            memory=InMemoryMemoryStore(),
            runs=InMemoryRunStore(),
            metrics=MetricsRegistry(enabled=cfg.metrics.enabled),
        )


class Prime:
    """The Executive Engineering Director. Plans, delegates, verifies,

    decides, coordinates, reports — and is structurally barred from
    implementing."""

    name = "prime"

    def __init__(self, services: PrimeServices, advisor: Advisor | None = None) -> None:
        self._services = services
        config = services.config
        self._advisor: Advisor = advisor or StructuredAdvisor()
        threshold = RiskLevel[config.governance.escalation_threshold.upper()]

        self.specialists = SpecialistRegistry(services.bus)
        self.escalations = EscalationCoordinator(services.bus, services.metrics)
        self._decisions = DecisionEngine(threshold)
        self._planner = PlanningEngine(config, services.router, services.gates)
        self._pins = DirectivePinsSource()
        self._tokens = TokenCoordinator(
            config, services.ledger, services.bus, services.metrics
        )
        self._context = ContextCoordinator(config, services.assembler, self._pins)
        self._memory = MemoryCoordinator(services.memory, services.hooks, services.bus)
        self._routing = RoutingCoordinator(
            services.router, services.bus, services.metrics
        )
        self._verification = VerificationCoordinator(
            services.verifiers, services.bus, services.metrics,
            require_evidence=config.quality.require_verification_evidence,
        )
        self._quality = QualityCoordinator(
            services.gates, services.bus, services.metrics,
            blocking_severity=blocking_severity_from_config(config),
        )
        self._orchestrator = OrchestrationEngine(
            config=config,
            bus=services.bus,
            hooks=services.hooks,
            policies=services.policies,
            metrics=services.metrics,
            runs=services.runs,
            tokens=self._tokens,
            context=self._context,
            routing=self._routing,
            verification=self._verification,
            quality=self._quality,
            escalations=self.escalations,
            specialists=self.specialists,
        )
        self._reports = ReportBuilder()
        self._started = False
        self._hook_detach: list[object] = []
        self.directives: dict[str, Directive] = {}

    # -- Subsystem contract --------------------------------------------------

    async def start(self) -> None:
        """Install the conduct rules and context sources; idempotent."""
        if self._started:
            return
        self._services.policies.add(PrimeConductPolicy())
        self._hook_detach.append(
            self._services.hooks.register(
                HookPoint.PRE_TOOL_USE, prime_tool_guard,
                priority=0, owner=_HOOK_OWNER,
            )
        )
        self._services.assembler.add_source(self._pins)
        for source in self._services.extra_context_sources:
            self._services.assembler.add_source(source)
        self._started = True

    async def stop(self) -> None:
        """Detach hook registrations; tolerates partial startup."""
        self._services.hooks.detach_owner(_HOOK_OWNER)
        self._hook_detach.clear()
        self._started = False

    def health(self) -> HealthReport:
        if not self._started:
            return HealthReport(HealthStatus.UNHEALTHY, "not started")
        pending = self.escalations.pending()
        if pending:
            return HealthReport(
                HealthStatus.DEGRADED,
                f"{len(pending)} escalation(s) awaiting the operator",
            )
        return HealthReport(HealthStatus.HEALTHY)

    # -- The directive pipeline ----------------------------------------------

    async def handle(self, objective: Objective) -> EngineeringReport:
        """Take one objective from intake to its engineering report."""
        if not self._started:
            raise PrimeNotStartedError("Prime.start() must run before handle()")
        active = sum(1 for d in self.directives.values() if not d.is_terminal)
        if active >= self._services.config.prime.max_active_directives:
            raise PrimeBusyError(
                f"{active} directives active; the configured maximum is "
                f"{self._services.config.prime.max_active_directives}"
            )

        directive = Directive(objective=objective)
        self.directives[directive.directive_id] = directive
        await self._emit(directive, CoreEvents.DIRECTIVE_RECEIVED,
                         {"statement": objective.statement})

        budget: TokenBudget | None = None
        run: WorkflowRun | None = None
        criteria_results: list[VerificationResult] = []
        outcome = DirectiveOutcome.FAILED
        try:
            # 1. Understand intent.
            directive.advance(DirectivePhase.ASSESSING)
            assessment = await self._advisor.assess(objective)
            directive.assessment = assessment
            if not assessment.clear:
                directive.advance(DirectivePhase.NEEDS_CLARIFICATION,
                                  f"{len(assessment.clarifications)} question(s)")
                outcome = DirectiveOutcome.NEEDS_CLARIFICATION
                return await self._conclude(directive, outcome, run,
                                            criteria_results, budget)

            # 2. Plan.
            directive.advance(DirectivePhase.PLANNING)
            items = await self._advisor.draft(objective, assessment)
            plan = self._planner.build(objective, items)
            directive.plan = plan
            await self._emit(directive, CoreEvents.PLAN_CREATED, {
                "steps": len(plan.spec.steps),
                "estimated_tokens": plan.estimate.safe_total_tokens,
                "requires_approval": plan.requires_approval,
            })

            # 3. Record the execution decision; escalate if it is not Prime's
            #    to make alone.
            approval_reasons = list(plan.approval_reasons)
            approval_reasons.extend(self._tokens.session_blockers(plan))
            max_risk = max(plan.step_risk.values(), default=RiskLevel.LOW)
            decision = self._decisions.classify(DecisionSignals(max_risk=max_risk))
            approved = not approval_reasons
            if approval_reasons:
                directive.advance(DirectivePhase.AWAITING_APPROVAL,
                                  "; ".join(approval_reasons))
                escalation = await self.escalations.raise_escalation(
                    directive, EscalationKind.PLAN_APPROVAL,
                    f"plan for {objective.statement!r} needs approval: "
                    + "; ".join(approval_reasons),
                    {"estimated_tokens": plan.estimate.safe_total_tokens,
                     "steps": len(plan.spec.steps),
                     "decision_type": decision.value},
                )
                approved = await self.escalations.wait(escalation)
                if not approved:
                    directive.failure_reason = (
                        f"plan refused by {escalation.resolver}: "
                        f"{escalation.resolution_note or 'no reason given'}"
                    )
                    outcome = DirectiveOutcome.CANCELLED
                    return await self._conclude(directive, outcome, run,
                                                criteria_results, budget)
                directive.advance(DirectivePhase.EXECUTING,
                                  f"plan approved by {escalation.resolver}")
            else:
                directive.advance(DirectivePhase.EXECUTING, "auto-approved")

            # 4. Execute (delegated).
            budget = self._tokens.open_directive_budget(directive, plan, approved)
            self._context.register(directive)
            run = await self._orchestrator.execute(directive)

            # 5. Verify the objective against evidence.
            directive.advance(DirectivePhase.VERIFYING)
            if objective.success_criteria:
                criteria_results = await self._verification.criteria_results(directive)
                satisfied = self._verification.all_satisfied(criteria_results)
            else:
                satisfied = True  # nothing to verify beyond the run itself
            if run.status.value == "succeeded" and satisfied:
                outcome = DirectiveOutcome.COMPLETED
            else:
                outcome = DirectiveOutcome.FAILED
                if run.status.value != "succeeded":
                    directive.failure_reason = self._orchestrator._failure_reason(run)
                else:
                    unmet = [
                        r.claim.statement for r in criteria_results
                        if not self._verification.accepted(r)
                    ]
                    directive.failure_reason = (
                        "success criteria not verified: " + "; ".join(unmet)
                    )
            return await self._conclude(directive, outcome, run,
                                        criteria_results, budget)

        except (AdvisorError, PlanningError, OrchestrationError) as exc:
            directive.failure_reason = str(exc)
            return await self._conclude(directive, DirectiveOutcome.FAILED, run,
                                        criteria_results, budget)

    async def _conclude(
        self,
        directive: Directive,
        outcome: DirectiveOutcome,
        run: WorkflowRun | None,
        criteria_results: list[VerificationResult],
        budget: TokenBudget | None,
    ) -> EngineeringReport:
        """The one exit path: release resources, remember, report, finish."""
        directive.advance(DirectivePhase.REPORTING, outcome.value)
        self._context.release(directive.directive_id)
        closed = None
        if budget is not None:
            closed = self._tokens.close(directive.directive_id)

        step_records = (
            self._orchestrator.step_records.get(run.run_id, {}) if run else {}
        )
        report = self._reports.build(
            directive=directive,
            outcome=outcome,
            run=run,
            step_records=step_records,
            criteria_results=criteria_results,
            step_spend=self._tokens.step_spend(directive.directive_id),
            budget=closed,
            spend_by_model=self._tokens.spend_by_model(),
            escalations=[
                self.escalations.get(eid) for eid in directive.escalation_ids
            ],
        )
        directive.report = report
        await self._memory.record_outcome(directive, outcome.value, report.summary)
        await self._emit(directive, CoreEvents.REPORT_ISSUED,
                         {"outcome": outcome.value, "summary": report.summary})

        if outcome is DirectiveOutcome.COMPLETED:
            directive.advance(DirectivePhase.COMPLETED)
            await self._emit(directive, CoreEvents.DIRECTIVE_COMPLETED, {})
        elif outcome is DirectiveOutcome.FAILED:
            directive.advance(DirectivePhase.FAILED, directive.failure_reason)
            await self._emit(directive, CoreEvents.DIRECTIVE_FAILED,
                             {"outcome": outcome.value,
                              "reason": directive.failure_reason})
        else:
            # CANCELLED and NEEDS_CLARIFICATION: no work failed — the
            # directive closed without an attempt (refused plan, or questions
            # for the operator). Both are honest terminal states, not failures.
            directive.advance(DirectivePhase.CANCELLED, outcome.value)
            await self._emit(directive, CoreEvents.DIRECTIVE_PHASE_CHANGED,
                             {"phase": DirectivePhase.CANCELLED.value,
                              "outcome": outcome.value})
        return report

    # -- Operator surface ------------------------------------------------------

    def resolve_escalation(self, escalation_id: str, *, approved: bool,
                           resolver: str, note: str = "") -> Escalation:
        """Pass-through to the escalation coordinator (which enforces that

        the resolver is not Prime)."""
        return self.escalations.resolve(
            escalation_id, approved=approved, resolver=resolver, note=note
        )

    async def _emit(self, directive: Directive, name: str,
                    payload: dict[str, object]) -> None:
        await self._services.bus.publish(Event(
            name, EventCategory.DIRECTIVE, dict(payload),
            source="prime", correlation_id=directive.directive_id,
        ))
