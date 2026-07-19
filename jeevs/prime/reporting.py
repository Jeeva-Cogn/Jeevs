"""Prime's reporting system — the final engineering report.

The report is Prime's deliverable to the operator: what was asked, what
happened, what the evidence says, what it cost, and what was decided along
the way. Reports are built entirely from recorded state — the directive, the
run, the ledger, the verification results — never from narration, so a
report can be regenerated from the audit trail and always agrees with it.

Every directive gets a report, whatever its outcome: success, failure,
cancellation, and needs-clarification all report. Prime never goes silent.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from jeevs.prime.decision import PrimeDecision
from jeevs.prime.escalation import Escalation
from jeevs.prime.orchestration import StepRecord
from jeevs.prime.state import Directive
from jeevs.tokens import TokenBudget
from jeevs.verification import VerificationResult
from jeevs.workflow import StepStatus, WorkflowRun


class DirectiveOutcome(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    NEEDS_CLARIFICATION = "needs_clarification"


@dataclass(frozen=True, slots=True)
class StepReport:
    step_id: str
    description: str
    status: str
    attempts: int
    specialist: str
    model_id: str
    tokens_spent: int
    gate: str
    gate_passed: bool | None
    failure_reason: str


@dataclass(frozen=True, slots=True)
class CriterionReport:
    criterion: str
    satisfied: bool
    evidence_summary: str


@dataclass(frozen=True, slots=True)
class SpendReport:
    estimated_tokens: int
    budget_limit: int
    actual_tokens: int
    by_model: tuple[tuple[str, int], ...]
    cost_units_estimated: float

    @property
    def utilization(self) -> float:
        return self.actual_tokens / self.budget_limit if self.budget_limit else 0.0


@dataclass(frozen=True, slots=True)
class EngineeringReport:
    directive_id: str
    objective_statement: str
    outcome: DirectiveOutcome
    summary: str
    intent_kind: str
    complexity: str
    steps: tuple[StepReport, ...]
    criteria: tuple[CriterionReport, ...]
    spend: SpendReport | None
    decisions: tuple[PrimeDecision, ...]
    escalations: tuple[str, ...]          # rendered one-line summaries
    clarifications: tuple[str, ...]       # populated for NEEDS_CLARIFICATION
    failure_reason: str
    generated_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class ReportBuilder:
    """Assembles the report from recorded state."""

    def build(
        self,
        directive: Directive,
        outcome: DirectiveOutcome,
        run: WorkflowRun | None,
        step_records: dict[str, StepRecord],
        criteria_results: list[VerificationResult],
        step_spend: dict[str, int],
        budget: TokenBudget | None,
        spend_by_model: dict[str, int],
        escalations: list[Escalation],
    ) -> EngineeringReport:
        assessment = directive.assessment
        steps = self._step_reports(run, step_records, step_spend)
        criteria = tuple(
            CriterionReport(
                criterion=result.claim.statement,
                satisfied=result.is_backed,
                evidence_summary="; ".join(e.summary for e in result.evidence)
                or f"{result.outcome.value} ({result.verifier}): {result.detail}",
            )
            for result in criteria_results
        )
        spend = None
        if budget is not None and directive.plan is not None:
            spend = SpendReport(
                estimated_tokens=directive.plan.estimate.safe_total_tokens,
                budget_limit=budget.limit,
                actual_tokens=budget.spent,
                by_model=tuple(sorted(spend_by_model.items())),
                cost_units_estimated=directive.plan.estimate.cost_units,
            )
        return EngineeringReport(
            directive_id=directive.directive_id,
            objective_statement=directive.objective.statement,
            outcome=outcome,
            summary=self._summary(directive, outcome, run),
            intent_kind=assessment.kind.value if assessment else "unknown",
            complexity=assessment.complexity.name.lower() if assessment else "unknown",
            steps=steps,
            criteria=criteria,
            spend=spend,
            decisions=tuple(directive.decisions),
            escalations=tuple(
                f"[{e.kind.value}] {e.summary} -> "
                + (
                    f"{'approved' if e.approved else 'refused'} by {e.resolver}"
                    if e.resolved else "unresolved"
                )
                for e in escalations
            ),
            clarifications=(
                assessment.clarifications
                if assessment and outcome is DirectiveOutcome.NEEDS_CLARIFICATION
                else ()
            ),
            failure_reason=directive.failure_reason,
        )

    @staticmethod
    def _step_reports(
        run: WorkflowRun | None,
        step_records: dict[str, StepRecord],
        step_spend: dict[str, int],
    ) -> tuple[StepReport, ...]:
        if run is None:
            return ()
        reports = []
        for state in run.steps.values():
            record = step_records.get(state.spec.step_id, StepRecord())
            reports.append(StepReport(
                step_id=state.spec.step_id,
                description=state.spec.description,
                status=state.status.value,
                attempts=state.attempts,
                specialist=str(state.output.get("assigned_specialist", "-")),
                model_id=record.model_id or "-",
                tokens_spent=step_spend.get(state.spec.step_id, 0),
                gate=state.spec.gate or "-",
                gate_passed=record.gate_passed,
                failure_reason=state.failure_reason,
            ))
        return tuple(reports)

    @staticmethod
    def _summary(
        directive: Directive, outcome: DirectiveOutcome, run: WorkflowRun | None
    ) -> str:
        if outcome is DirectiveOutcome.NEEDS_CLARIFICATION:
            count = len(directive.assessment.clarifications) if directive.assessment else 0
            return f"objective needs clarification: {count} question(s) for the operator"
        if outcome is DirectiveOutcome.CANCELLED:
            return directive.failure_reason or "directive cancelled"
        if run is None:
            return directive.failure_reason or "directive concluded before execution"
        done = sum(1 for s in run.steps.values() if s.status is StepStatus.SUCCEEDED)
        total = len(run.steps)
        if outcome is DirectiveOutcome.COMPLETED:
            return (f"objective achieved: {done}/{total} steps succeeded, "
                    "all success criteria verified")
        return f"objective not achieved: {done}/{total} steps succeeded; {directive.failure_reason}"


def render_markdown(report: EngineeringReport) -> str:
    """The operator-facing rendering of an engineering report."""
    lines: list[str] = [
        f"# Engineering Report — {report.outcome.value.replace('_', ' ')}",
        "",
        f"**Directive:** `{report.directive_id}`",
        f"**Objective:** {report.objective_statement}",
        f"**Intent / complexity:** {report.intent_kind} / {report.complexity}",
        f"**Generated:** {report.generated_at.isoformat()}",
        "",
        "## Summary",
        "",
        report.summary,
    ]
    if report.clarifications:
        lines += ["", "## Clarifications needed", ""]
        lines += [f"1. {q}" if i == 0 else f"{i + 1}. {q}"
                  for i, q in enumerate(report.clarifications)]
    if report.criteria:
        lines += ["", "## Success criteria", "",
                  "| Criterion | Verified | Evidence |", "|---|---|---|"]
        lines += [
            f"| {c.criterion} | {'yes' if c.satisfied else 'NO'} | {c.evidence_summary} |"
            for c in report.criteria
        ]
    if report.steps:
        lines += ["", "## Execution", "",
                  "| Step | Status | Attempts | Specialist | Model | Tokens | Gate |",
                  "|---|---|---|---|---|---|---|"]
        for s in report.steps:
            gate = s.gate if s.gate_passed is None else (
                f"{s.gate} ({'passed' if s.gate_passed else 'FAILED'})"
            )
            lines.append(
                f"| {s.step_id} | {s.status} | {s.attempts} | {s.specialist} "
                f"| {s.model_id} | {s.tokens_spent} | {gate} |"
            )
        failures = [s for s in report.steps if s.failure_reason]
        if failures:
            lines += ["", "### Step failures", ""]
            lines += [f"- **{s.step_id}**: {s.failure_reason}" for s in failures]
    if report.spend is not None:
        sp = report.spend
        lines += ["", "## Spend", "",
                  f"- Estimated: {sp.estimated_tokens} tokens "
                  f"(~{sp.cost_units_estimated:.0f} cost units)",
                  f"- Actual: {sp.actual_tokens} tokens "
                  f"({sp.utilization:.0%} of the {sp.budget_limit}-token budget)"]
        lines += [f"- {model}: {tokens} tokens" for model, tokens in sp.by_model]
    if report.decisions:
        lines += ["", "## Decisions", ""]
        lines += [
            f"- [{d.decision_type.value}] {d.question} → **{d.chosen}** ({d.reason})"
            for d in report.decisions
        ]
    if report.escalations:
        lines += ["", "## Escalations", ""]
        lines += [f"- {summary}" for summary in report.escalations]
    if report.failure_reason and report.outcome is DirectiveOutcome.FAILED:
        lines += ["", "## Failure", "", report.failure_reason]
    return "\n".join(lines) + "\n"
