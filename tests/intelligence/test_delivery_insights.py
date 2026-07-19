"""Delivery learning: observations aggregate; the operator gate holds."""

from pathlib import Path

import pytest

from jeevs.delivery import DeliveryOutcome
from jeevs.intelligence import (
    DeliveryLearning,
    ImprovementState,
    SelfApprovalError,
)
from tests.delivery.conftest import (
    DeliveryStubExecutor,
    delivery_scripts,
    make_director,
    make_prime,
)
from tests.delivery.test_director import todo_request


async def learned_from_real_deliveries(tmp_path: Path) -> DeliveryLearning:
    learning = DeliveryLearning()

    # A clean delivery.
    executor = DeliveryStubExecutor(delivery_scripts())
    prime, services = await make_prime(executor)
    clean = await make_director(prime, services, tmp_path / "a").deliver(
        todo_request())
    assert clean.outcome == DeliveryOutcome.COMPLETED
    learning.ingest(clean)

    # A delivery that needed a security fix round.
    executor2 = DeliveryStubExecutor(delivery_scripts(insecure_first=True))
    prime2, services2 = await make_prime(executor2)
    fixed = await make_director(prime2, services2, tmp_path / "b").deliver(
        todo_request())
    assert fixed.outcome == DeliveryOutcome.COMPLETED
    learning.ingest(fixed)
    return learning


async def test_reports_aggregate_recorded_facts(tmp_path: Path) -> None:
    learning = await learned_from_real_deliveries(tmp_path)

    engineering = learning.engineering_report()
    assert engineering.evidence_count == 2
    # The security review failure from the fix-loop delivery is a finding.
    assert any("security" in f for f in engineering.findings)
    # Chronic unmeasured dimensions surface as evidence-gap findings.
    assert any("unmeasured" in f for f in engineering.findings)

    prompts = learning.prompt_report()
    assert any("fix round(s)" in f for f in prompts.findings)
    assert "review the" in prompts.findings[0]

    architecture = learning.architecture_report()
    # Both designs were approved first try with full coverage: no findings,
    # and the empty report says so honestly.
    assert architecture.findings == ()
    assert "honest report" in architecture.render()

    summary = learning.summary()
    assert summary["deliveries"] == 2
    assert summary["completed"] == 2
    assert summary["total_fix_rounds"] == 1
    assert summary["mean_quality_confidence"] is not None


async def test_proposals_require_the_operator(tmp_path: Path) -> None:
    learning = await learned_from_real_deliveries(tmp_path)
    case = learning.open_case("todo-app")
    assert case.state is ImprovementState.DRAFT
    assert case.lessons  # lessons carry the findings + evidence

    learning.pipeline.submit_for_review(case.case_id)

    # Prime (or any self-identifying agent) cannot approve its own lessons.
    with pytest.raises(SelfApprovalError):
        learning.pipeline.decide(case.case_id, approved=True, reviewer="prime")

    decided = learning.pipeline.decide(
        case.case_id, approved=True, reviewer="operator",
        notes="agreed: register a tests runner",
    )
    assert decided.state is ImprovementState.APPROVED
    assert decided.reviewer == "operator"
