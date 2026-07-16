"""Planning engine: DAG validation, estimates, approval reasons, fail-fast."""

import pytest

from jeevs.governance import RiskLevel
from jeevs.prime import PlanningError
from jeevs.prime.planning import PlanningEngine
from jeevs.quality import GateRegistry, QualityGate
from jeevs.routing import ModelRouter

from tests.conftest import item, make_config, objective


@pytest.fixture
def planner() -> PlanningEngine:
    gates = GateRegistry()
    gates.register(QualityGate("code-change"))
    return PlanningEngine(make_config(), ModelRouter(), gates)


def test_plan_builds_with_estimates(planner: PlanningEngine) -> None:
    obj = objective(item("a"), item("b", depends_on=("a",), gate="code-change"))
    plan = planner.build(obj, obj.work_items)
    assert [s.step_id for s in plan.spec.steps] == ["a", "b"]
    # Two steps at the 2000+1000 defaults; safety factor 1.5.
    assert plan.estimate.raw_total_tokens == 6_000
    assert plan.estimate.safe_total_tokens == 9_000
    assert plan.estimate.fits_task_budget
    assert not plan.requires_approval
    assert {e.model_id for e in plan.estimate.steps} == {"claude-sonnet-5"}


def test_cycle_is_a_planning_error(planner: PlanningEngine) -> None:
    obj = objective(item("a", depends_on=("b",)), item("b", depends_on=("a",)))
    with pytest.raises(PlanningError, match="cycle"):
        planner.build(obj, obj.work_items)


def test_unknown_gate_fails_at_planning(planner: PlanningEngine) -> None:
    obj = objective(item("a", gate="no-such-gate"))
    with pytest.raises(PlanningError, match="no-such-gate"):
        planner.build(obj, obj.work_items)


def test_oversized_context_demands_a_split(planner: PlanningEngine) -> None:
    obj = objective(item("a", expected_context_tokens=500_000))
    with pytest.raises(PlanningError, match="split the step"):
        planner.build(obj, obj.work_items)


def test_high_risk_and_big_spend_require_approval(planner: PlanningEngine) -> None:
    obj = objective(
        item("deploy", risk=RiskLevel.HIGH),
        item("bulk", expected_context_tokens=140_000, expected_output_tokens=20_000),
    )
    plan = planner.build(obj, obj.work_items)
    assert plan.requires_approval
    reasons = " ".join(plan.approval_reasons)
    assert "deploy" in reasons                # the risky step is named
    assert "auto-approval ceiling" in reasons  # 163k > 150k ceiling


def test_empty_plan_is_refused(planner: PlanningEngine) -> None:
    obj = objective()
    with pytest.raises(PlanningError, match="no work items"):
        planner.build(obj, obj.work_items)
