"""Engineering quality benchmarking: scores only from recorded evidence."""

from pathlib import Path

from jeevs.delivery import (
    DeliveryOutcome,
    ReportDigest,
    ReviewKind,
    ReviewReport,
    ReviewResult,
    render_quality_markdown,
    score_delivery,
)
from jeevs.delivery.architecture import ConventionArchitect
from tests.delivery.conftest import (
    DeliveryStubExecutor,
    delivery_scripts,
    make_director,
    make_prime,
)
from tests.delivery.test_architecture import prd
from tests.delivery.test_director import todo_request


def full_review(*, security_passed: bool = True) -> ReviewReport:
    return ReviewReport(
        results=(
            ReviewResult(ReviewKind.LINT, True, "compiled cleanly"),
            ReviewResult(ReviewKind.SECURITY, security_passed,
                         "scan " + ("clean" if security_passed else "findings")),
            ReviewResult(ReviewKind.DOCUMENTATION, True, "docs present"),
            ReviewResult(ReviewKind.TESTS, True, "12 tests passed"),
        ),
        missing=(ReviewKind.PERFORMANCE, ReviewKind.ARCHITECTURE),
    )


async def test_scores_come_from_recorded_state() -> None:
    design = (await ConventionArchitect().design(prd())).design
    assert design is not None
    digests = (ReportDigest("completed", "deliver", "achieved"),)
    report = score_delivery(prd(), design, digests, full_review())

    assert report.dimension("requirement_coverage").score == 100.0
    assert report.dimension("code_quality").measured
    assert report.dimension("test_quality").score == 100.0
    # Performance had no runner: not measured, and it drags confidence via
    # evidence coverage instead of pretending to be perfect.
    perf = report.dimension("performance")
    assert not perf.measured
    assert report.evidence_coverage < 1.0
    measured_scores = [d.score for d in report.dimensions if d.measured]
    assert report.confidence < sum(measured_scores) / len(measured_scores)


async def test_failed_security_review_hits_the_score() -> None:
    design = (await ConventionArchitect().design(prd())).design
    assert design is not None
    good = score_delivery(prd(), design, (), full_review())
    bad = score_delivery(prd(), design, (), full_review(security_passed=False))
    assert bad.dimension("security").score == 0.0
    assert bad.confidence < good.confidence


async def test_architecture_revisions_discount() -> None:
    design = (await ConventionArchitect().design(prd())).design
    assert design is not None
    clean = score_delivery(prd(), design, (), full_review())
    revised = score_delivery(prd(), design, (), full_review(),
                             architecture_revisions=2)
    assert clean.dimension("architecture_quality").score == 100.0
    assert revised.dimension("architecture_quality").score == 60.0


async def test_no_review_means_nothing_measured_from_reviews() -> None:
    design = (await ConventionArchitect().design(prd())).design
    assert design is not None
    report = score_delivery(prd(), design, (), None)
    for name in ("code_quality", "security", "performance", "documentation"):
        assert not report.dimension(name).measured
    assert "no self-review" in report.dimension("code_quality").basis
    # Serialization round-trip (values round to one decimal on the wire).
    from jeevs.delivery import EngineeringQualityReport
    restored = EngineeringQualityReport.from_dict(report.as_dict())
    assert restored.as_dict() == report.as_dict()


async def test_delivery_produces_the_quality_report(tmp_path: Path) -> None:
    executor = DeliveryStubExecutor(delivery_scripts())
    prime, services = await make_prime(executor)
    director = make_director(prime, services, tmp_path)
    report = await director.deliver(todo_request())

    assert report.outcome == DeliveryOutcome.COMPLETED
    assert report.quality is not None
    assert report.quality.confidence > 0
    quality_md = (report.workspace_root / "QUALITY_REPORT.md").read_text()
    assert "Engineering Quality Report" in quality_md
    assert "**not measured**" in quality_md  # honest gaps disclosed
    assert (report.workspace_root / "artifacts/quality-report.json").exists()
    text = render_quality_markdown(report.quality)
    assert "Delivery confidence" in text
