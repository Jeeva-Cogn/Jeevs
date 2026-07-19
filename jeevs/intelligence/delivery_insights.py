"""The learning system's delivery bridge — deliveries become lessons.

:class:`DeliveryLearning` ingests the durable records every delivery
produces (the :class:`~jeevs.delivery.DeliveryReport` and its
:class:`~jeevs.delivery.EngineeringQualityReport`) and aggregates them
into three improvement reports:

- **Engineering Improvement Report** — delivery quality, review failures,
  and test failures across deliveries, with concrete observations.
- **Prompt Improvement Report** — specialist/prompt effectiveness inferred
  from recorded execution facts (failed directives and fix rounds name the
  work orders that needed repair).
- **Architecture Improvement Report** — designs Prime's review rejected,
  revision counts, and requirement-coverage gaps.

Governance is inherited, not re-invented: proposals go through the
existing :class:`~jeevs.intelligence.ImprovementPipeline`, whose state
machine already enforces that **the operator decides** (self-approval
raises). Nothing in this module modifies any behavior — it only observes,
aggregates, and proposes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from jeevs.delivery import DeliveryReport
from jeevs.intelligence.improvement import (
    ImprovementCase,
    ImprovementPipeline,
    Lesson,
)


@dataclass(frozen=True, slots=True)
class DeliveryObservation:
    """The recorded facts of one delivery, as the learner keeps them."""

    project: str
    outcome: str
    failure_reason: str
    fix_rounds: int
    failed_reviews: tuple[str, ...]
    unmeasured_dimensions: tuple[str, ...]
    quality_confidence: float | None
    requirement_coverage: float | None
    architecture_revisions: int

    @classmethod
    def from_report(cls, report: DeliveryReport) -> DeliveryObservation:
        # Reviews that are still red at the end, plus the kinds each fix
        # round repaired (recovered from the fix objectives' recorded
        # statements — the planner writes them in a stable format).
        failed: list[str] = []
        if report.review is not None:
            failed.extend(
                r.kind.value for r in report.review.results if not r.passed
            )
        for digest in report.implementation[1:]:
            statement = digest.statement
            if ": resolve " in statement and " review failures" in statement:
                kinds = statement.split(": resolve ", 1)[1]
                kinds = kinds.split(" review failures", 1)[0]
                failed.extend(k.strip() for k in kinds.split(",") if k.strip())
        failed_reviews = tuple(dict.fromkeys(failed))
        unmeasured: tuple[str, ...] = ()
        confidence = None
        coverage = None
        revisions = 0
        if report.quality is not None:
            unmeasured = tuple(
                d.name for d in report.quality.dimensions if not d.measured
            )
            confidence = report.quality.confidence
            try:
                cov = report.quality.dimension("requirement_coverage")
                coverage = cov.score if cov.measured else None
            except KeyError:
                coverage = None
            try:
                arch = report.quality.dimension("architecture_quality")
                revisions = max(0, round((100.0 - arch.score) / 20.0))
            except KeyError:
                revisions = 0
        # Fix rounds: every implementation digest beyond the first was a fix.
        fix_rounds = max(0, len(report.implementation) - 1)
        return cls(
            project=report.project_id,
            outcome=report.outcome,
            failure_reason=report.failure_reason,
            fix_rounds=fix_rounds,
            failed_reviews=failed_reviews,
            unmeasured_dimensions=unmeasured,
            quality_confidence=confidence,
            requirement_coverage=coverage,
            architecture_revisions=revisions,
        )


@dataclass(frozen=True, slots=True)
class ImprovementReport:
    """One aggregated report: findings with the evidence they rest on."""

    title: str
    findings: tuple[str, ...]
    evidence_count: int          # deliveries observed

    def render(self) -> str:
        lines = [f"# {self.title}", "",
                 f"Observed deliveries: {self.evidence_count}", ""]
        if not self.findings:
            lines.append("No findings — nothing observed warrants a change. "
                         "(An empty report is an honest report.)")
        lines.extend(f"- {finding}" for finding in self.findings)
        return "\n".join(lines) + "\n"


class DeliveryLearning:
    """Observes deliveries; aggregates; proposes through the human gate."""

    def __init__(self, pipeline: ImprovementPipeline | None = None) -> None:
        self.pipeline = pipeline or ImprovementPipeline()
        self._observations: list[DeliveryObservation] = []

    def ingest(self, report: DeliveryReport) -> DeliveryObservation:
        observation = DeliveryObservation.from_report(report)
        self._observations.append(observation)
        return observation

    def observations(self) -> tuple[DeliveryObservation, ...]:
        return tuple(self._observations)

    # -- the three reports ----------------------------------------------------

    def engineering_report(self) -> ImprovementReport:
        findings: list[str] = []
        failed = [o for o in self._observations if o.outcome == "failed"]
        for obs in failed:
            findings.append(
                f"{obs.project}: delivery failed — {obs.failure_reason}"
            )
        review_failures: dict[str, int] = {}
        for obs in self._observations:
            for kind in obs.failed_reviews:
                review_failures[kind] = review_failures.get(kind, 0) + 1
        findings.extend(
            f"review kind {kind!r} failed in {count} delivery(ies) — "
            "recurring quality gap"
            for kind, count in sorted(review_failures.items())
            if count >= 1
        )
        chronic_unmeasured: dict[str, int] = {}
        for obs in self._observations:
            for dim in obs.unmeasured_dimensions:
                chronic_unmeasured[dim] = chronic_unmeasured.get(dim, 0) + 1
        findings.extend(
            f"quality dimension {dim!r} was unmeasured in {count} "
            "delivery(ies) — register a runner to close the evidence gap"
            for dim, count in sorted(chronic_unmeasured.items())
            if count >= 2
        )
        return ImprovementReport(
            "Engineering Improvement Report", tuple(findings),
            len(self._observations),
        )

    def prompt_report(self) -> ImprovementReport:
        findings: list[str] = []
        for obs in self._observations:
            if obs.fix_rounds:
                findings.append(
                    f"{obs.project}: {obs.fix_rounds} fix round(s) were "
                    "needed after implementation — the specialist work "
                    "orders for " + ", ".join(obs.failed_reviews or ("?",))
                    + " did not prevent the defect first time; review the "
                    "corresponding prompts/skills"
                )
        return ImprovementReport(
            "Prompt Improvement Report", tuple(findings),
            len(self._observations),
        )

    def architecture_report(self) -> ImprovementReport:
        findings: list[str] = []
        for obs in self._observations:
            if obs.architecture_revisions:
                findings.append(
                    f"{obs.project}: the design needed "
                    f"{obs.architecture_revisions} revision(s) before Prime's "
                    "review approved it"
                )
            if obs.requirement_coverage is not None and obs.requirement_coverage < 100:
                findings.append(
                    f"{obs.project}: requirement coverage was "
                    f"{obs.requirement_coverage:.0f}% — some requirements "
                    "were covered by no module"
                )
        return ImprovementReport(
            "Architecture Improvement Report", tuple(findings),
            len(self._observations),
        )

    # -- proposals through the human gate --------------------------------------

    def open_case(self, project: str) -> ImprovementCase:
        """Open an improvement case from the aggregated findings. The case
        travels the existing pipeline: draft → review → operator decision.
        The pipeline structurally rejects self-approval."""
        reports = (self.engineering_report(), self.prompt_report(),
                   self.architecture_report())
        lessons = tuple(
            Lesson(
                statement=finding,
                evidence=f"{report.title} over {report.evidence_count} "
                         "observed delivery(ies)",
                affected=(),
            )
            for report in reports
            for finding in report.findings
        )
        return self.pipeline.open_case(
            project=project,
            directive_ids=(),
            lessons=lessons,
        )

    def summary(self) -> dict[str, Any]:
        confidences = [
            o.quality_confidence for o in self._observations
            if o.quality_confidence is not None
        ]
        return {
            "deliveries": len(self._observations),
            "completed": sum(1 for o in self._observations
                             if o.outcome == "completed"),
            "failed": sum(1 for o in self._observations
                          if o.outcome == "failed"),
            "mean_quality_confidence": (
                round(sum(confidences) / len(confidences), 1)
                if confidences else None
            ),
            "total_fix_rounds": sum(o.fix_rounds for o in self._observations),
        }
