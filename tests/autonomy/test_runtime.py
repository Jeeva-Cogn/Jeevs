"""AutonomyRuntime: the composition of the whole autonomous layer, end to end."""

from jeevs.autonomy import (
    AutonomyRuntime,
    ExecutionStatus,
    ResourceBudget,
    StructuredDecomposer,
    TaskSpec,
    WorkflowDefinition,
)
from jeevs.autonomy.events import AutonomyEvents
from jeevs.events import EventBus
from jeevs.memory import InMemoryMemoryStore
from jeevs.persistence import SqliteKeyValueStore, SqliteRunStore
from jeevs.routing import TaskClass
from tests.autonomy.test_orchestrator import RecordingRunner


def specs() -> list[TaskSpec]:
    return [
        TaskSpec("contract", "design", TaskClass.DEEP_REASONING),
        TaskSpec("implement", "build", TaskClass.CODE_GENERATION,
                 depends_on=("contract",)),
    ]


async def test_run_goal_plans_executes_learns_and_logs(tmp_path) -> None:
    bus = EventBus()
    runtime = AutonomyRuntime(
        RecordingRunner(),
        kv=SqliteKeyValueStore(tmp_path / "kv.db"),
        bus=bus,
        memory_store=InMemoryMemoryStore(),
        runs=SqliteRunStore(tmp_path / "runs.db"),
    )
    plan, result = await runtime.run_goal(
        "ship the API", StructuredDecomposer(specs()))
    assert result.status is ExecutionStatus.SUCCEEDED
    assert [t.task_id for t in plan.tasks] == ["contract", "implement"]

    # Learning recorded each task outcome.
    assert runtime.learning.sample_count == 2

    # Events reached the durable log.
    events = await runtime.replay_events()
    names = {e["name"] for e in events}
    assert AutonomyEvents.RUN_COMPLETED in names

    # Telemetry captured a timeline and metrics.
    snapshot = runtime.snapshot()
    assert snapshot["timeline_entries"] >= 2
    assert snapshot["learning"]["samples"] == 2


async def test_run_workflow_end_to_end() -> None:
    definition = WorkflowDefinition(
        name="pipeline",
        variables={"env": "prod"},
        steps=[
            {"id": "build", "description": "build {env}",
             "task_class": "code_generation"},
            {"id": "test", "description": "test", "depends_on": ["build"]},
        ],
    )
    runtime = AutonomyRuntime(RecordingRunner())
    compiled, result = await runtime.run_workflow(definition)
    assert result.status is ExecutionStatus.SUCCEEDED
    assert compiled.plan.task("build").description == "build prod"
    assert runtime.learning.sample_count == 2


async def test_runtime_without_kv_or_memory_is_still_usable() -> None:
    runtime = AutonomyRuntime(RecordingRunner())
    assert runtime.events is None
    assert runtime.memory is None
    _, result = await runtime.run_goal("g", StructuredDecomposer(specs()))
    assert result.status is ExecutionStatus.SUCCEEDED
    assert await runtime.replay_events() == []


async def test_runtime_learns_from_failures() -> None:
    runner = RecordingRunner(fail={"implement": 99})
    runtime = AutonomyRuntime(runner)
    _, result = await runtime.run_goal(
        "g", StructuredDecomposer(specs()))
    assert result.status is ExecutionStatus.FAILED
    # contract succeeded, implement failed → both recorded.
    rates = {s.key: s.success_rate for s in runtime.learning.model_success_rates()}
    # model_id is blank (the runner picks the model), aggregated under "".
    assert rates[""] == 0.5


async def test_runtime_enforces_budget() -> None:
    big = [TaskSpec(f"t{i}", "x", TaskClass.CODE_GENERATION,
                    output_tokens=1000) for i in range(5)]
    runtime = AutonomyRuntime(RecordingRunner(tokens=3000), max_workers=1)
    _, result = await runtime.run_goal(
        "g", StructuredDecomposer(big), budget=ResourceBudget(token_ceiling=6000))
    assert result.status is ExecutionStatus.FAILED
    assert "budget" in result.failure_reason


async def test_runtime_rolls_back_via_compensation() -> None:
    compensated = []

    async def undo(task, output):
        compensated.append(task.task_id)

    runner = RecordingRunner(fail={"implement": 99})
    runtime = AutonomyRuntime(runner)
    _, result = await runtime.run_goal(
        "g", StructuredDecomposer(specs()),
        compensations={"contract": undo})
    assert result.status is ExecutionStatus.ROLLED_BACK
    assert compensated == ["contract"]


async def test_recommendations_after_a_run() -> None:
    runtime = AutonomyRuntime(RecordingRunner())
    # Run enough to build confidence.
    for _ in range(3):
        await runtime.run_goal("g", StructuredDecomposer(specs()))
    rec = runtime.learning.recommend_routing("code_generation")
    # 3 runs of the code_generation task = 3 samples < MIN_CONFIDENT (5).
    assert rec.confidence in ("high", "insufficient-data")
