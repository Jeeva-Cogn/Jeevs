"""Delivery planning: PRD + design compile to a real specialist objective."""

import pytest

from jeevs.delivery import (
    ConventionArchitect,
    DeliveryPlanner,
    DeliveryPlanningError,
    LaneRoster,
    ReviewKind,
    ReviewResult,
)
from jeevs.organization import load_organization
from jeevs.prime import IntentKind
from tests.delivery.test_architecture import prd


@pytest.fixture
def planner() -> DeliveryPlanner:
    return DeliveryPlanner(load_organization())


async def test_objective_addresses_real_specialists(planner: DeliveryPlanner) -> None:
    design = (await ConventionArchitect().design(prd())).design
    assert design is not None
    objective = planner.build_objective(prd(), design)

    assert objective.kind is IntentKind.BUILD
    assert objective.success_criteria == prd().acceptance_criteria
    ids = [item.item_id for item in objective.work_items]
    assert ids == [
        "module-domain", "module-storage", "module-api", "module-web",
        "assurance-security", "assurance-tests", "assurance-docs",
        "assurance-review",
    ]
    by_id = {item.item_id: item for item in objective.work_items}
    # Deterministic routing: every step is tagged for its specialist.
    assert by_id["module-domain"].description.startswith(
        "[specialist:python-domain-modeling-engineer]"
    )
    assert by_id["module-web"].description.startswith(
        "[specialist:web-design-systems-engineer]"
    )
    # Dependencies mirror the design; assurance follows the modules.
    assert by_id["module-api"].depends_on == ("module-domain", "module-storage")
    assert set(by_id["assurance-review"].depends_on) >= {
        "module-domain", "assurance-tests", "assurance-security",
    }
    # Budgets and gates come from the specialists' specs, not invented.
    assert by_id["module-domain"].gate == "code-change"
    assert by_id["module-domain"].expected_context_tokens == 16_000
    # Covered requirements are spelled out in the work order.
    assert "R1: create items" in by_id["module-domain"].description


async def test_unknown_roster_specialist_fails_honestly() -> None:
    roster = LaneRoster(
        lanes=dict(LaneRoster.default().lanes),
        security="nonexistent-engineer",
        fixers=dict(LaneRoster.default().fixers),
    )
    planner = DeliveryPlanner(load_organization(), roster)
    design = (await ConventionArchitect().design(prd())).design
    assert design is not None
    with pytest.raises(DeliveryPlanningError, match="nonexistent-engineer"):
        planner.build_objective(prd(), design)


def test_fix_objective_carries_review_evidence(planner: DeliveryPlanner) -> None:
    failure = ReviewResult(
        kind=ReviewKind.SECURITY, passed=False,
        summary="1 security finding(s)",
        details="todo_app/domain.py:7: hardcoded secret assignment",
        evidence="pattern scan (6 named patterns) over 4 file(s)",
    )
    objective = planner.build_fix_objective(prd(), (failure,), 1)
    assert objective.kind is IntentKind.FIX
    item = objective.work_items[0]
    assert item.item_id == "fix-security"
    assert "hardcoded secret assignment" in item.description
    assert objective.success_criteria == (
        "the security review failure is addressed",
    )


def test_fix_objective_requires_failures(planner: DeliveryPlanner) -> None:
    with pytest.raises(DeliveryPlanningError):
        planner.build_fix_objective(prd(), (), 1)
