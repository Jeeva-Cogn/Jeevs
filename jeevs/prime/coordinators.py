"""Prime's resource coordinators: tokens, context, memory, routing.

Each coordinator is Prime's disciplined interface to one OS engine. They add
directive-level bookkeeping and event emission; they never duplicate engine
logic, and nothing in Prime touches an engine except through its
coordinator — one seam per subsystem keeps the integration auditable.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from jeevs.config import JeevsConfig
from jeevs.context import (
    AssembledContext,
    ContextAssembler,
    ContextItem,
    ContextQuery,
    ContextTier,
)
from jeevs.events import CoreEvents, Event, EventBus, EventCategory
from jeevs.hooks import HookPoint, HookRegistry
from jeevs.memory import MemoryKind, MemoryQuery, MemoryRecord, MemoryStore
from jeevs.metrics import CoreMetrics, MetricsRegistry
from jeevs.prime.planning import ExecutionPlan, StepEstimate
from jeevs.prime.state import Directive
from jeevs.routing import ModelRouter, RoutingDecision, RoutingRequest, TaskClass
from jeevs.tokens import (
    BudgetExceededError,
    BudgetScope,
    Charge,
    ChargeOutcome,
    TokenBudget,
    TokenLedger,
)

logger = logging.getLogger("jeevs.prime")


def estimate_tokens(text: str) -> int:
    """Uniform coarse estimate (~4 chars/token) used for pinned items;

    actuals reconcile at charge time, per the context engine's design."""
    return len(text) // 4 + 1


class TokenCoordinator:
    """Directive budgets on the shared ledger, plus session-level tracking.

    Phase 2 scope note: the ledger has no budget hierarchy yet, so the
    directive's TASK budget is authoritative and session enforcement is an
    admission check against a running total (hierarchical roll-up arrives
    with the persistent ledger).
    """

    def __init__(self, config: JeevsConfig, ledger: TokenLedger, bus: EventBus,
                 metrics: MetricsRegistry) -> None:
        self._config = config
        self._ledger = ledger
        self._bus = bus
        self._metrics = metrics
        self.session_spent = 0
        self._step_spend: dict[str, dict[str, int]] = {}  # directive -> step -> tokens

    def session_blockers(self, plan: ExecutionPlan) -> list[str]:
        remaining = self._config.tokens.session_budget - self.session_spent
        if plan.estimate.safe_total_tokens > remaining:
            return [
                f"estimated spend {plan.estimate.safe_total_tokens} tokens exceeds "
                f"the session's remaining {remaining}"
            ]
        return []

    def open_directive_budget(self, directive: Directive, plan: ExecutionPlan,
                              approved: bool) -> TokenBudget:
        """Size the budget to the safe estimate; an unapproved plan is also

        capped at the configured task budget (approval lifts the cap)."""
        limit = plan.estimate.safe_total_tokens
        if not approved:
            limit = min(limit, self._config.tokens.task_budget)
        budget = TokenBudget(
            scope=BudgetScope.TASK,
            scope_id=directive.directive_id,
            limit=limit,
            warn_fraction=self._config.tokens.warn_fraction,
            compact_fraction=self._config.tokens.compaction_trigger_fraction,
        )
        self._ledger.open_budget(budget)
        self._step_spend[directive.directive_id] = {}
        return budget

    def remaining(self, directive_id: str) -> int:
        return self._ledger.get(BudgetScope.TASK, directive_id).remaining

    def affordable(self, directive_id: str, estimate: StepEstimate) -> bool:
        return estimate.total_tokens <= self.remaining(directive_id)

    def extend(self, directive_id: str, extra_tokens: int) -> None:
        """Operator-approved budget extension (never self-granted)."""
        self._ledger.get(BudgetScope.TASK, directive_id).limit += extra_tokens

    async def charge_step(
        self, directive_id: str, step_id: str, model_id: str,
        input_tokens: int, output_tokens: int, purpose: str,
    ) -> ChargeOutcome:
        """Charge actual spend; emits threshold events on edge crossings and

        re-raises exhaustion after announcing it."""
        charge = Charge(
            scope_id=step_id,
            model=model_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            purpose=purpose,
        )
        try:
            outcome = self._ledger.charge(BudgetScope.TASK, directive_id, charge)
        except BudgetExceededError:
            await self._bus.publish(Event(
                CoreEvents.BUDGET_EXHAUSTED, EventCategory.RESOURCE,
                {"directive_id": directive_id, "step_id": step_id,
                 "attempted_tokens": charge.total},
                source="prime", correlation_id=directive_id,
            ))
            raise
        self.session_spent += charge.total
        per_step = self._step_spend.setdefault(directive_id, {})
        per_step[step_id] = per_step.get(step_id, 0) + charge.total
        self._metrics.count(
            CoreMetrics.TOKENS_SPENT_TOTAL, charge.total, {"model": model_id}
        )
        if outcome.crossed_warn:
            await self._bus.publish(Event(
                CoreEvents.BUDGET_THRESHOLD, EventCategory.RESOURCE,
                {"directive_id": directive_id,
                 "utilization": round(outcome.budget.utilization, 3)},
                source="prime", correlation_id=directive_id,
            ))
        if outcome.crossed_compact:
            await self._bus.publish(Event(
                CoreEvents.COMPACTION_TRIGGERED, EventCategory.RESOURCE,
                {"directive_id": directive_id},
                source="prime", correlation_id=directive_id,
            ))
        return outcome

    def step_spend(self, directive_id: str) -> dict[str, int]:
        return dict(self._step_spend.get(directive_id, {}))

    def close(self, directive_id: str) -> TokenBudget:
        budget = self._ledger.close_budget(BudgetScope.TASK, directive_id)
        self._metrics.gauge(
            CoreMetrics.BUDGET_UTILIZATION, budget.utilization,
            {"scope": "task"},
        )
        return budget

    def spend_by_model(self) -> dict[str, int]:
        return self._ledger.spend_by_model()


class DirectivePinsSource:
    """ContextSource pinning each active directive's non-negotiables —

    objective, success criteria, constraints — into every assembly for that
    directive (matched by correlation id)."""

    name = "prime.directive"

    def __init__(self) -> None:
        self._pins: dict[str, list[ContextItem]] = {}

    def register(self, directive: Directive) -> None:
        objective = directive.objective
        texts = [("objective", f"Objective: {objective.statement}")]
        if objective.success_criteria:
            criteria = "\n".join(f"- {c}" for c in objective.success_criteria)
            texts.append(("success-criteria", f"Success criteria:\n{criteria}"))
        if objective.constraints:
            constraints = "\n".join(f"- {c}" for c in objective.constraints)
            texts.append(("constraints", f"Constraints:\n{constraints}"))
        self._pins[directive.directive_id] = [
            ContextItem(
                key=f"directive:{directive.directive_id}:{label}",
                content=text,
                token_count=estimate_tokens(text),
                tier=ContextTier.PINNED,
                relevance=1.0,
                provenance=f"prime.directive/{directive.directive_id}",
            )
            for label, text in texts
        ]

    def release(self, directive_id: str) -> None:
        self._pins.pop(directive_id, None)

    async def collect(self, query: ContextQuery) -> list[ContextItem]:
        if query.correlation_id is None:
            return []
        return list(self._pins.get(query.correlation_id, []))


class ContextCoordinator:
    """Envelope computation and per-step assembly through the shared

    assembler (hook-governed there), with the directive's pins registered."""

    def __init__(self, config: JeevsConfig, assembler: ContextAssembler,
                 pins: DirectivePinsSource) -> None:
        self._config = config
        self._assembler = assembler
        self._pins = pins

    def register(self, directive: Directive) -> None:
        self._pins.register(directive)

    def release(self, directive_id: str) -> None:
        self._pins.release(directive_id)

    def envelope(self, estimate: StepEstimate, remaining_budget: int) -> int:
        """The context the step may consume: the configured assembly ceiling,

        capped by what the budget can still afford after reserving output."""
        ceiling = (
            self._config.context.max_context_tokens
            - self._config.context.reserved_output_tokens
        )
        affordable = remaining_budget - estimate.output_tokens
        return max(0, min(ceiling, estimate.context_tokens, affordable))

    async def assemble_for_step(
        self, directive: Directive, task_class: TaskClass,
        description: str, budget_tokens: int,
    ) -> AssembledContext:
        query = ContextQuery(
            purpose=f"execute-step:{task_class.value}",
            description=description,
            correlation_id=directive.directive_id,
        )
        return await self._assembler.assemble(query, budget_tokens)


class MemoryCoordinator:
    """Directive outcomes into episodic memory (through the redaction hook),

    prior experience out (for planning context)."""

    def __init__(self, store: MemoryStore, hooks: HookRegistry, bus: EventBus) -> None:
        self._store = store
        self._hooks = hooks
        self._bus = bus

    async def record_outcome(self, directive: Directive, outcome: str,
                             summary: str) -> MemoryRecord | None:
        """Write the episodic record; a PRE_MEMORY_WRITE block (redaction

        policy) skips the write rather than bypassing the hook."""
        payload = {
            "kind": MemoryKind.EPISODIC.value,
            "subject": directive.objective.project or directive.directive_id,
            "content": summary,
            "tags": ["directive", outcome],
            "source": "prime",
        }
        chain = await self._hooks.run(HookPoint.PRE_MEMORY_WRITE, payload)
        if not chain.allowed:
            logger.warning(
                "memory write blocked by %s: %s", chain.blocked_by, chain.reason
            )
            return None
        record = MemoryRecord(
            kind=MemoryKind.EPISODIC,
            subject=str(chain.payload["subject"]),
            content=str(chain.payload["content"]),
            source="prime",
            tags=tuple(chain.payload["tags"]),
        )
        await self._store.write(record)
        await self._bus.publish(Event(
            CoreEvents.MEMORY_WRITTEN, EventCategory.KNOWLEDGE,
            {"record_id": record.record_id, "subject": record.subject},
            source="prime", correlation_id=directive.directive_id,
        ))
        return record

    async def recall_for_planning(self, project: str, statement: str) -> list[MemoryRecord]:
        return await self._store.recall(MemoryQuery(
            kinds=(MemoryKind.EPISODIC, MemoryKind.PROCEDURAL),
            subject=project or None,
            text=statement,
            limit=8,
        ))


class RoutingCoordinator:
    """Per-attempt model selection with event emission and failure skipping."""

    def __init__(self, router: ModelRouter, bus: EventBus, metrics: MetricsRegistry) -> None:
        self._router = router
        self._bus = bus
        self._metrics = metrics

    async def route_step(
        self, directive_id: str, step_id: str, task_class: TaskClass,
        context_tokens: int, remaining_budget: int, expected_output: int,
        failed_models: frozenset[str],
    ) -> RoutingDecision:
        decision = self._router.route(
            RoutingRequest(
                task_class=task_class,
                context_tokens=context_tokens,
                remaining_budget=remaining_budget,
                expected_output=expected_output,
            ),
            skip=failed_models,
        )
        await self._bus.publish(Event(
            CoreEvents.MODEL_SELECTED, EventCategory.WORKFLOW,
            {"step_id": step_id, "model": decision.model.model_id,
             "reason": decision.reason},
            source="prime", correlation_id=directive_id,
        ))
        if decision.was_fallback:
            self._metrics.count(CoreMetrics.MODEL_FALLBACKS_TOTAL)
            await self._bus.publish(Event(
                CoreEvents.MODEL_FALLBACK, EventCategory.WORKFLOW,
                {"step_id": step_id, "model": decision.model.model_id},
                source="prime", correlation_id=directive_id,
            ))
        return decision
