"""Prime's planning engine and execution planner.

Turns a drafted work decomposition into an :class:`ExecutionPlan`: a
validated workflow DAG plus resource estimates and the approval verdict.
Planning is where problems are cheapest, so everything checkable is checked
here — DAG validity, gate existence, per-step context fit, routability, and
affordability — before a single step executes.

Estimation model (documented limits, no false precision):

- Per-step tokens = declared expectations, or the config defaults
  (``prime.default_step_context_tokens`` / ``default_step_output_tokens``).
- The plan total is multiplied by ``prime.estimate_safety_factor`` before
  budgets are opened — estimates are optimistic; budgets must not be.
- Cost is reported in *cost units* (tokens × the routed model's relative
  ``cost_tier``), because exact currency pricing deliberately lives outside
  the OS (`docs/subsystems/model-routing.md`); units are comparable across
  plans, which is what approval decisions need.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass

from jeevs.config import JeevsConfig
from jeevs.governance import RiskLevel
from jeevs.prime.intent import Objective, WorkItem
from jeevs.quality import GateRegistry
from jeevs.routing import ModelRouter, NoRouteError, RoutingRequest
from jeevs.workflow import StepSpec, WorkflowSpec


class PlanningError(RuntimeError):
    """The declared work cannot become a valid, affordable, routable plan."""


@dataclass(frozen=True, slots=True)
class StepEstimate:
    step_id: str
    model_id: str
    cost_tier: int
    context_tokens: int
    output_tokens: int

    @property
    def total_tokens(self) -> int:
        return self.context_tokens + self.output_tokens

    @property
    def cost_units(self) -> float:
        return float(self.total_tokens * self.cost_tier)


@dataclass(frozen=True, slots=True)
class PlanEstimate:
    steps: tuple[StepEstimate, ...]
    raw_total_tokens: int
    safe_total_tokens: int       # raw × safety factor; what budgets are sized to
    cost_units: float
    peak_context_tokens: int
    fits_task_budget: bool


@dataclass(frozen=True, slots=True)
class ExecutionPlan:
    """Everything orchestration needs, decided before execution begins."""

    spec: WorkflowSpec
    estimate: PlanEstimate
    step_risk: Mapping[str, RiskLevel]
    requires_approval: bool
    approval_reasons: tuple[str, ...]


class PlanningEngine:
    """Builds and vets execution plans from drafted work items."""

    def __init__(
        self,
        config: JeevsConfig,
        router: ModelRouter,
        gates: GateRegistry,
    ) -> None:
        self._config = config
        self._router = router
        self._gates = gates
        self._escalation_threshold = RiskLevel[config.governance.escalation_threshold.upper()]

    def build(self, objective: Objective, items: tuple[WorkItem, ...]) -> ExecutionPlan:
        if not items:
            raise PlanningError("cannot plan an objective with no work items")

        spec = WorkflowSpec(
            name=f"directive:{(objective.project or objective.statement)[:60]}",
            description=objective.statement,
            steps=tuple(self._to_step(item) for item in items),
        )
        try:
            spec.validate()
        except ValueError as exc:
            raise PlanningError(f"invalid workflow DAG: {exc}") from exc

        self._check_gates(spec)
        estimates = tuple(self._estimate_step(item) for item in items)
        plan_estimate = self._aggregate(estimates)
        step_risk = {item.item_id: item.risk for item in items}
        reasons = self._approval_reasons(step_risk, plan_estimate)

        return ExecutionPlan(
            spec=spec,
            estimate=plan_estimate,
            step_risk=step_risk,
            requires_approval=bool(reasons),
            approval_reasons=tuple(reasons),
        )

    def _to_step(self, item: WorkItem) -> StepSpec:
        context = item.expected_context_tokens or self._config.prime.default_step_context_tokens
        output = item.expected_output_tokens or self._config.prime.default_step_output_tokens
        return StepSpec(
            step_id=item.item_id,
            description=item.description,
            task_class=item.task_class,
            depends_on=item.depends_on,
            gate=item.gate,
            token_budget=context + output,
            max_retries=self._config.workflow.max_step_retries,
            optional=item.optional,
        )

    def _check_gates(self, spec: WorkflowSpec) -> None:
        """A spec referencing an unregistered gate is a planning bug —

        caught here, not at step completion."""
        for step in spec.steps:
            if step.gate is not None:
                try:
                    self._gates.get(step.gate)
                except KeyError as exc:
                    raise PlanningError(str(exc)) from exc

    def _estimate_step(self, item: WorkItem) -> StepEstimate:
        context = item.expected_context_tokens or self._config.prime.default_step_context_tokens
        output = item.expected_output_tokens or self._config.prime.default_step_output_tokens

        context_cfg = self._config.context
        envelope = context_cfg.max_context_tokens - context_cfg.reserved_output_tokens
        if context > envelope:
            raise PlanningError(
                f"work item {item.item_id!r} expects {context} context tokens; the "
                f"assembly envelope is {envelope} — split the step"
            )
        try:
            decision = self._router.route(
                RoutingRequest(
                    task_class=item.task_class,
                    context_tokens=context,
                    remaining_budget=self._config.tokens.task_budget,
                    expected_output=output,
                )
            )
        except NoRouteError as exc:
            raise PlanningError(f"work item {item.item_id!r} is unroutable: {exc}") from exc

        return StepEstimate(
            step_id=item.item_id,
            model_id=decision.model.model_id,
            cost_tier=decision.model.cost_tier,
            context_tokens=context,
            output_tokens=output,
        )

    def _aggregate(self, estimates: tuple[StepEstimate, ...]) -> PlanEstimate:
        raw_total = sum(e.total_tokens for e in estimates)
        safe_total = math.ceil(raw_total * self._config.prime.estimate_safety_factor)
        return PlanEstimate(
            steps=estimates,
            raw_total_tokens=raw_total,
            safe_total_tokens=safe_total,
            cost_units=sum(e.cost_units for e in estimates),
            peak_context_tokens=max(e.context_tokens for e in estimates),
            fits_task_budget=safe_total <= self._config.tokens.task_budget,
        )

    def _approval_reasons(
        self, step_risk: Mapping[str, RiskLevel], estimate: PlanEstimate
    ) -> list[str]:
        reasons: list[str] = []
        risky = sorted(
            step_id
            for step_id, risk in step_risk.items()
            if risk >= self._escalation_threshold
        )
        if risky:
            reasons.append(
                f"steps at/above the {self._escalation_threshold.name} escalation "
                f"threshold: {', '.join(risky)}"
            )
        ceiling = self._config.prime.auto_approve_token_ceiling
        if estimate.safe_total_tokens > ceiling:
            reasons.append(
                f"estimated spend {estimate.safe_total_tokens} tokens exceeds the "
                f"auto-approval ceiling of {ceiling}"
            )
        if not estimate.fits_task_budget:
            reasons.append(
                f"estimated spend {estimate.safe_total_tokens} tokens exceeds the "
                f"task budget of {self._config.tokens.task_budget}; approval "
                "extends the budget to the estimate"
            )
        return reasons
