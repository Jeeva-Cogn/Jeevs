"""Engineering quality benchmarking — scores from recorded state only.

After a delivery, :func:`score_delivery` computes the Engineering Quality
Report from the facts the lifecycle recorded: the PRD, the reviewed design,
the engineering report digests, and the self-review results. Rules:

- Every dimension names its inputs. A dimension whose inputs were not
  recorded is **not measured** (``measured=False``) and is excluded from
  the aggregate — a missing test run lowers *confidence coverage*, it never
  silently counts as 100.
- Scores are 0–100 with the arithmetic in the open (each
  :class:`QualityDimension` carries its ``basis`` string).
- Delivery confidence is the evidence-weighted aggregate: the mean of the
  measured dimensions, scaled by the fraction of dimensions that were
  measurable at all. High confidence therefore requires both good scores
  and broad evidence.

The report renders to ``QUALITY_REPORT.md`` and serializes for
checkpoints, the learning system, and the command center.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from jeevs.delivery.architecture import ArchitectureDesign
from jeevs.delivery.deliverables import ReportDigest
from jeevs.delivery.requirements import ProductRequirements
from jeevs.delivery.review import ReviewKind, ReviewReport


@dataclass(frozen=True, slots=True)
class QualityDimension:
    """One scored dimension with its evidence basis."""

    name: str
    score: float                # 0–100; meaningful only when measured
    measured: bool
    basis: str                  # what the number was computed from

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "score": round(self.score, 1),
                "measured": self.measured, "basis": self.basis}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> QualityDimension:
        return cls(name=str(data["name"]), score=float(data["score"]),
                   measured=bool(data["measured"]), basis=str(data["basis"]))


@dataclass(frozen=True, slots=True)
class EngineeringQualityReport:
    """The delivery's quality benchmark."""

    project: str
    dimensions: tuple[QualityDimension, ...]
    confidence: float           # 0–100, evidence-weighted
    evidence_coverage: float    # fraction of dimensions that were measured

    def dimension(self, name: str) -> QualityDimension:
        for dim in self.dimensions:
            if dim.name == name:
                return dim
        raise KeyError(name)

    def as_dict(self) -> dict[str, Any]:
        return {
            "project": self.project,
            "dimensions": [d.as_dict() for d in self.dimensions],
            "confidence": round(self.confidence, 1),
            "evidence_coverage": round(self.evidence_coverage, 3),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EngineeringQualityReport:
        return cls(
            project=str(data["project"]),
            dimensions=tuple(QualityDimension.from_dict(d)
                             for d in data.get("dimensions", [])),
            confidence=float(data["confidence"]),
            evidence_coverage=float(data["evidence_coverage"]),
        )


def _review_dimension(name: str, review: ReviewReport | None,
                      kind: ReviewKind) -> QualityDimension:
    if review is None:
        return QualityDimension(name, 0.0, False, "no self-review was executed")
    result = next((r for r in review.results if r.kind is kind), None)
    if result is None or not result.executed:
        return QualityDimension(
            name, 0.0, False,
            f"the {kind.value} review did not execute"
            + ("" if result else " (no runner registered)"),
        )
    return QualityDimension(
        name, 100.0 if result.passed else 0.0, True,
        f"{kind.value} review: {result.summary}",
    )


def score_delivery(
    prd: ProductRequirements,
    design: ArchitectureDesign,
    digests: tuple[ReportDigest, ...],
    review: ReviewReport | None,
    *,
    architecture_revisions: int = 0,
) -> EngineeringQualityReport:
    """Compute the quality report from what the delivery actually recorded."""
    dims: list[QualityDimension] = []

    # Requirement coverage: declared requirement ids covered by the design.
    declared = set(prd.requirement_ids())
    covered = {req for module in design.modules for req in module.covers}
    if declared:
        fraction = len(declared & covered) / len(declared)
        dims.append(QualityDimension(
            "requirement_coverage", fraction * 100, True,
            f"{len(declared & covered)}/{len(declared)} requirement ids "
            "covered by design modules",
        ))
    else:
        dims.append(QualityDimension(
            "requirement_coverage", 0.0, False, "the PRD declares no requirements",
        ))

    # Architecture quality: an approved design, discounted per revision the
    # review forced before approval.
    dims.append(QualityDimension(
        "architecture_quality",
        max(0.0, 100.0 - 20.0 * architecture_revisions), True,
        f"design approved by Prime's review after {architecture_revisions} "
        "revision(s)",
    ))

    dims.append(_review_dimension("code_quality", review, ReviewKind.LINT))
    dims.append(_review_dimension("security", review, ReviewKind.SECURITY))
    dims.append(_review_dimension("performance", review, ReviewKind.PERFORMANCE))
    dims.append(_review_dimension("documentation", review,
                                  ReviewKind.DOCUMENTATION))

    # Test quality: the tests review when it ran; otherwise the recorded
    # directive outcomes (verified success criteria) as a weaker basis.
    tests_dim = _review_dimension("test_quality", review, ReviewKind.TESTS)
    if not tests_dim.measured and digests:
        completed = sum(1 for d in digests if d.outcome == "completed")
        tests_dim = QualityDimension(
            "test_quality", completed / len(digests) * 100, True,
            f"no tests review ran; basis is directive verification: "
            f"{completed}/{len(digests)} directive(s) completed with "
            "verified success criteria",
        )
    dims.append(tests_dim)

    measured = [d for d in dims if d.measured]
    coverage = len(measured) / len(dims) if dims else 0.0
    confidence = (
        (sum(d.score for d in measured) / len(measured)) * coverage
        if measured else 0.0
    )
    return EngineeringQualityReport(
        project=prd.project_name,
        dimensions=tuple(dims),
        confidence=confidence,
        evidence_coverage=coverage,
    )


def render_quality_markdown(report: EngineeringQualityReport) -> str:
    lines = [
        f"# Engineering Quality Report — {report.project}",
        "",
        f"**Delivery confidence:** {report.confidence:.1f}/100 "
        f"(evidence coverage {report.evidence_coverage:.0%} — unmeasured "
        "dimensions reduce confidence; they never inflate it)",
        "",
        "| Dimension | Score | Measured | Basis |",
        "|---|---|---|---|",
    ]
    for dim in report.dimensions:
        score = f"{dim.score:.0f}" if dim.measured else "—"
        measured = "yes" if dim.measured else "**not measured**"
        lines.append(f"| {dim.name} | {score} | {measured} | {dim.basis} |")
    lines.append("")
    return "\n".join(lines)
