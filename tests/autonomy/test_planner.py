"""Autonomous planner: decomposition, graph, estimates, replanning, honesty."""

import pytest

from jeevs.agents import CognitionError, CognitionRequest, CognitionResponse
from jeevs.autonomy import (
    GoalPlanner,
    ModelDecomposer,
    PlannedTask,
    PlanValidationError,
    StructuredDecomposer,
    TaskSpec,
    default_retry,
    parallel_batches,
)
from jeevs.governance import RiskLevel
from jeevs.routing import TaskClass


def specs() -> list[TaskSpec]:
    return [
        TaskSpec("contract", "design the API contract", TaskClass.DEEP_REASONING,
                 risk=RiskLevel.MEDIUM),
        TaskSpec("schema", "design the DB schema", TaskClass.DEEP_REASONING,
                 risk=RiskLevel.MEDIUM),
        TaskSpec("implement", "implement the routes", TaskClass.CODE_GENERATION,
                 depends_on=("contract", "schema"), risk=RiskLevel.MEDIUM),
        TaskSpec("review", "review the diff", TaskClass.CODE_REVIEW,
                 depends_on=("implement",), risk=RiskLevel.LOW),
    ]


async def test_structured_decomposition_produces_executable_plan() -> None:
    planner = GoalPlanner(StructuredDecomposer(specs()))
    plan = await planner.plan("ship the invoices API")
    assert [t.task_id for t in plan.tasks] == ["contract", "schema",
                                               "implement", "review"]
    # It compiles to the frozen workflow contract (validates as a DAG).
    spec = plan.to_workflow_spec()
    assert len(spec.steps) == 4
    assert spec.steps[2].depends_on == ("contract", "schema")


async def test_parallel_batches_identified() -> None:
    planner = GoalPlanner(StructuredDecomposer(specs()))
    plan = await planner.plan("goal")
    batches = plan.estimate.parallel_batches
    # contract and schema have no deps → same first batch (parallelisable).
    assert batches[0] == ("contract", "schema")
    assert batches[1] == ("implement",)
    assert batches[2] == ("review",)
    assert plan.estimate.max_parallelism == 2


async def test_cost_time_risk_estimates() -> None:
    planner = GoalPlanner(StructuredDecomposer(specs()))
    plan = await planner.plan("goal")
    est = plan.estimate
    assert est.total_tokens == sum(t.total_tokens for t in plan.tasks)
    assert est.total_cost_units > 0
    # Wall-clock (critical path) is shorter than strictly sequential, because
    # contract and schema overlap.
    assert est.wall_clock_seconds < est.sequential_seconds
    assert est.peak_risk is RiskLevel.MEDIUM
    assert 0.0 < est.risk_score <= 1.0


async def test_retry_strategy_generated_per_risk() -> None:
    low = default_retry(TaskClass.CLASSIFICATION, RiskLevel.LOW)
    high = default_retry(TaskClass.CODE_GENERATION, RiskLevel.HIGH)
    assert low.max_attempts <= 2
    assert high.max_attempts == 4
    assert high.delay_for(2) == high.base_delay_seconds * high.backoff
    planner_task = PlannedTask("t", "x", TaskClass.CODE_GENERATION,
                               risk=RiskLevel.HIGH,
                               retry=high)
    assert planner_task.retry.max_attempts == 4


async def test_estimates_are_labelled_as_projections() -> None:
    plan = await GoalPlanner(StructuredDecomposer(specs())).plan("goal")
    assert any("projection" in n or "not measurements" in n for n in plan.notes)


async def test_unknown_dependency_rejected() -> None:
    bad = [TaskSpec("a", "x", depends_on=("ghost",))]
    with pytest.raises(PlanValidationError, match="unknown tasks"):
        await GoalPlanner(StructuredDecomposer(bad)).plan("goal")


async def test_cycle_rejected() -> None:
    cyclic = [
        TaskSpec("a", "x", depends_on=("b",)),
        TaskSpec("b", "y", depends_on=("a",)),
    ]
    with pytest.raises((PlanValidationError, ValueError)):
        await GoalPlanner(StructuredDecomposer(cyclic)).plan("goal")


async def test_duplicate_ids_rejected() -> None:
    dup = [TaskSpec("a", "x"), TaskSpec("a", "y")]
    with pytest.raises(PlanValidationError, match="duplicate"):
        await GoalPlanner(StructuredDecomposer(dup)).plan("goal")


async def test_empty_decomposition_rejected() -> None:
    with pytest.raises(PlanValidationError, match="no tasks"):
        await GoalPlanner(StructuredDecomposer([])).plan("goal")


# -- dynamic replanning ---------------------------------------------------------

async def test_replan_drops_completed_and_prunes_deps() -> None:
    planner = GoalPlanner(StructuredDecomposer(specs()))
    plan = await planner.plan("goal")
    revised = planner.replan(plan, completed=["contract", "schema"])
    assert [t.task_id for t in revised.tasks] == ["implement", "review"]
    # implement's deps on completed tasks are pruned → it is now a root.
    assert revised.task("implement").depends_on == ()
    assert revised.estimate.parallel_batches[0] == ("implement",)


async def test_replan_blocks_tasks_downstream_of_a_failure() -> None:
    planner = GoalPlanner(StructuredDecomposer(specs()))
    plan = await planner.plan("goal")
    revised = planner.replan(plan, completed=["schema"], failed=["contract"])
    # implement depended on the failed contract → unreachable; review too.
    assert [t.task_id for t in revised.tasks] == []
    assert any("blocked by failures" in n for n in revised.notes)


# -- model-backed decomposition (real seam, honest parsing) ---------------------

class ScriptedCognition:
    def __init__(self, content: str) -> None:
        self.content = content

    async def generate(self, request: CognitionRequest) -> CognitionResponse:
        return CognitionResponse(content=self.content, input_tokens=50,
                                 output_tokens=40)


async def test_model_decomposition_parses_json_tasks() -> None:
    content = (
        'Here is the plan:\n'
        '[{"id": "a", "description": "design", "task_class": "deep_reasoning", '
        '"depends_on": [], "risk": "medium"}, '
        '{"id": "b", "description": "build", "task_class": "code_generation", '
        '"depends_on": ["a"], "risk": "high"}]'
    )
    planner = GoalPlanner(ModelDecomposer(ScriptedCognition(content)))
    plan = await planner.plan("build a thing")
    assert [t.task_id for t in plan.tasks] == ["a", "b"]
    assert plan.task("b").risk is RiskLevel.HIGH
    assert plan.task("b").retry.max_attempts == 4


async def test_model_decomposition_rejects_non_json() -> None:
    planner = GoalPlanner(ModelDecomposer(ScriptedCognition("no json here")))
    with pytest.raises(PlanValidationError, match="no JSON task array"):
        await planner.plan("goal")


async def test_model_decomposition_rejects_bad_task_class() -> None:
    content = '[{"description": "x", "task_class": "telepathy"}]'
    planner = GoalPlanner(ModelDecomposer(ScriptedCognition(content)))
    with pytest.raises(PlanValidationError):
        await planner.plan("goal")


async def test_model_decomposition_failure_is_explicit_not_faked() -> None:
    class Failing:
        async def generate(self, request):
            raise CognitionError("no model configured")

    planner = GoalPlanner(ModelDecomposer(Failing()))
    with pytest.raises(PlanValidationError, match="decomposition failed"):
        await planner.plan("goal")


def test_parallel_batches_helper() -> None:
    tasks = (
        PlannedTask("a", "x", TaskClass.CODE_GENERATION),
        PlannedTask("b", "y", TaskClass.CODE_GENERATION),
        PlannedTask("c", "z", TaskClass.CODE_GENERATION, depends_on=("a", "b")),
    )
    assert parallel_batches(tasks) == [("a", "b"), ("c",)]
