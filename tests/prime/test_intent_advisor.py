"""Intent assessment and the deterministic advisor's no-invention rule."""

import pytest

from jeevs.governance import RiskLevel
from jeevs.prime import (
    AdvisorError,
    ComplexityTier,
    IntentKind,
    Objective,
    StructuredAdvisor,
    WorkItem,
)
from jeevs.routing import TaskClass

from tests.conftest import item, objective


async def test_structured_objective_is_clear() -> None:
    advisor = StructuredAdvisor()
    assessment = await advisor.assess(objective(item("a"), item("b", depends_on=("a",))))
    assert assessment.clear
    assert assessment.kind is IntentKind.BUILD
    assert assessment.complexity is ComplexityTier.STANDARD


async def test_missing_criteria_and_items_yield_specific_questions() -> None:
    advisor = StructuredAdvisor()
    assessment = await advisor.assess(Objective(statement="make it good"))
    assert not assessment.clear
    joined = " ".join(assessment.clarifications).lower()
    assert "success criteria" in joined
    assert "work items" in joined


async def test_advisor_never_drafts_unclear_objectives() -> None:
    advisor = StructuredAdvisor()
    bare = Objective(statement="make it good")
    assessment = await advisor.assess(bare)
    with pytest.raises(AdvisorError):
        await advisor.draft(bare, assessment)


async def test_draft_rejects_duplicate_ids_and_unknown_deps() -> None:
    advisor = StructuredAdvisor()
    duplicated = objective(item("a"), item("a"))
    assessment = await advisor.assess(duplicated)
    with pytest.raises(AdvisorError, match="duplicate"):
        await advisor.draft(duplicated, assessment)

    dangling = objective(item("a", depends_on=("ghost",)))
    assessment = await advisor.assess(dangling)
    with pytest.raises(AdvisorError, match="unknown items"):
        await advisor.draft(dangling, assessment)


def test_complexity_tiers() -> None:
    from jeevs.prime.intent import classify_complexity

    one_low = (item("a", risk=RiskLevel.LOW),)
    assert classify_complexity(one_low) is ComplexityTier.TRIVIAL
    one_high = (item("a", risk=RiskLevel.HIGH),)
    assert classify_complexity(one_high) is ComplexityTier.STANDARD
    six = tuple(item(f"s{i}") for i in range(6))
    assert classify_complexity(six) is ComplexityTier.COMPLEX
    many = tuple(item(f"s{i}") for i in range(21))
    assert classify_complexity(many) is ComplexityTier.PROGRAM


def test_kind_inference_is_conservative() -> None:
    from jeevs.prime.intent import infer_kind

    review_only = objective(item("r", task_class=TaskClass.CODE_REVIEW))
    assert infer_kind(review_only) is IntentKind.IMPROVE
    analysis = objective(item("c", task_class=TaskClass.CLASSIFICATION))
    assert infer_kind(analysis) is IntentKind.INVESTIGATE
    hinted = Objective(statement="x", kind=IntentKind.OPERATE)
    assert infer_kind(hinted) is IntentKind.OPERATE
