"""Intelligence collector — observation without interference.

Subscribes to the event bus (a public seam; emitters are unaware) and reads
concluded runs to build observations. It never blocks, never vetoes, and
never emits control signals — a collector failure loses a dashboard, not
work (the metrics-system philosophy, extended to full resource records).
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from jeevs.events import EventBus
from jeevs.intelligence.records import (
    BudgetKind,
    BudgetReading,
    DirectiveObservation,
    ObservationStore,
    StepObservation,
)
from jeevs.organization import OrganizationRegistry, ReasoningBudget
from jeevs.prime import Prime
from jeevs.workflow import StepStatus

_ALLOWANCE = {ReasoningBudget.MINIMAL: 1, ReasoningBudget.STANDARD: 2,
              ReasoningBudget.DEEP: 4}


class IntelligenceCollector:
    """Builds observations from events plus concluded directives."""

    def __init__(self, store: ObservationStore, org: OrganizationRegistry) -> None:
        self.store = store
        self._org = org
        self._event_counts: dict[str, dict[str, int]] = defaultdict(
            lambda: defaultdict(int)
        )
        self._unsubscribe = None

    def attach(self, bus: EventBus) -> None:
        """Observe the live event stream (verification/escalation tallies)."""
        self._unsubscribe = bus.subscribe("*", self._on_event)

    def detach(self) -> None:
        if self._unsubscribe is not None:
            self._unsubscribe()
            self._unsubscribe = None

    def _on_event(self, event: Any) -> None:
        if event.correlation_id:
            self._event_counts[event.correlation_id][event.name] += 1

    # -- ingestion of concluded work ------------------------------------------

    def ingest_directive(self, prime: Prime, directive_id: str) -> None:
        """Build observations for one concluded directive from Prime's own

        records (directive, run state, step records) — read-only access to
        surfaces Prime already exposes."""
        directive = prime.directives[directive_id]
        counts = self._event_counts.get(directive_id, {})
        run = None
        step_records: dict[str, Any] = {}
        if directive.run_id is not None:
            run = prime._services.runs._runs.get(directive.run_id)  # reference store
            step_records = prime._orchestrator.step_records.get(directive.run_id, {})

        total_tokens = 0
        total_duration = 0.0
        if run is not None:
            for step_id, state in run.steps.items():
                if state.status in (StepStatus.PENDING, StepStatus.READY,
                                    StepStatus.SKIPPED):
                    continue
                output = state.output
                metrics = output.get("metrics", {})
                spec_id = str(output.get("specialist_id", ""))
                observation = self._step_observation(
                    directive_id, step_id, spec_id, state, metrics, step_records
                )
                self.store.add_step(observation)
                total_tokens += observation.tokens_spent
                total_duration += observation.duration_ms

        report = directive.report
        self.store.add_directive(DirectiveObservation(
            directive_id=directive_id,
            project=directive.objective.project,
            outcome=report.outcome.value if report else directive.phase.value,
            steps=len(run.steps) if run else 0,
            duration_ms=total_duration,
            tokens_spent=total_tokens,
            escalations=len(directive.escalation_ids),
            clarifications=1 if (report and report.clarifications) else 0,
            verification_failures=counts.get("verification.check.failed", 0),
        ))

    def _step_observation(self, directive_id: str, step_id: str, spec_id: str,
                          state: Any, metrics: dict, step_records: dict) -> StepObservation:
        budgets: list[BudgetReading] = []
        gate_passed = None
        model_id = str(state.output.get("assigned_model", "-"))
        record = step_records.get(step_id)
        if record is not None:
            gate_passed = record.gate_passed
            model_id = record.model_id or model_id
        if spec_id and spec_id in {s.specialist_id for s in self._org.specialists()}:
            spec = self._org.get(spec_id)
            budgets = [
                BudgetReading(BudgetKind.TOKEN,
                              float(metrics.get("tokens_spent", 0)),
                              float(spec.token_budget)),
                BudgetReading(BudgetKind.REASONING,
                              float(metrics.get("cognition_calls", 0)),
                              float(_ALLOWANCE[spec.reasoning])),
                BudgetReading(BudgetKind.CONTEXT,
                              float(min(metrics.get("tokens_spent", 0),
                                        spec.context_budget)),
                              float(spec.context_budget)),
                BudgetReading(BudgetKind.EXECUTION,
                              float(state.attempts),
                              float(state.spec.max_retries + 1)),
            ]
        return StepObservation(
            directive_id=directive_id,
            step_id=step_id,
            specialist_id=spec_id or "-",
            task_class=state.spec.task_class.value,
            model_id=model_id,
            succeeded=state.status is StepStatus.SUCCEEDED,
            attempts=state.attempts,
            duration_ms=float(metrics.get("duration_ms", 0.0)),
            tokens_spent=int(metrics.get("tokens_spent", 0)),
            cognition_calls=int(metrics.get("cognition_calls", 0)),
            capability_calls=int(metrics.get("capability_calls", 0)),
            skills_consumed=tuple(state.output.get("skills_consumed", ())),
            gate=state.spec.gate or "-",
            gate_passed=gate_passed,
            failure_reason=state.failure_reason,
            budgets=tuple(budgets),
        )
