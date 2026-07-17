"""Cross-module integration: realistic autonomous scenarios end to end.

These exercise the modules together the way a deployment does — planning,
parallel execution with control, durable events and telemetry, learning, and
declarative workflows — rather than any single unit in isolation.
"""

import asyncio

import pytest

from jeevs.agents import CognitionRequest, CognitionResponse
from jeevs.autonomy import (
    AutonomousOrchestrator,
    AutonomyRuntime,
    ExecutionStatus,
    GoalPlanner,
    ModelDecomposer,
    ResourceBudget,
    StructuredDecomposer,
    TaskSpec,
    WorkflowDefinition,
    compile_workflow,
)
from jeevs.autonomy.events import AutonomyEvents, EventLog
from jeevs.events import EventBus, EventCategory
from jeevs.governance import RiskLevel
from jeevs.memory import InMemoryMemoryStore
from jeevs.persistence import SqliteKeyValueStore, SqliteRunStore
from jeevs.routing import TaskClass
from tests.autonomy.test_orchestrator import RecordingRunner

# -- a full autonomous run, model-decomposed ------------------------------------

class PlanningCognition:
    """A model that returns a real JSON plan for the decomposer."""

    async def generate(self, request: CognitionRequest) -> CognitionResponse:
        content = (
            '[{"id": "design", "description": "design", '
            '"task_class": "deep_reasoning", "depends_on": [], "risk": "medium"},'
            '{"id": "build_a", "description": "build a", '
            '"task_class": "code_generation", "depends_on": ["design"], '
            '"risk": "medium"},'
            '{"id": "build_b", "description": "build b", '
            '"task_class": "code_generation", "depends_on": ["design"], '
            '"risk": "medium"},'
            '{"id": "ship", "description": "ship", "task_class": "code_review", '
            '"depends_on": ["build_a", "build_b"], "risk": "high"}]'
        )
        return CognitionResponse(content=content, input_tokens=100,
                                 output_tokens=80)


async def test_model_decomposed_goal_runs_with_parallelism(tmp_path) -> None:
    bus = EventBus()
    runtime = AutonomyRuntime(
        RecordingRunner(delay=0.01),
        kv=SqliteKeyValueStore(tmp_path / "kv.db"),
        bus=bus,
        runs=SqliteRunStore(tmp_path / "runs.db"),
    )
    plan, result = await runtime.run_goal(
        "ship a service", ModelDecomposer(PlanningCognition()))
    assert result.status is ExecutionStatus.SUCCEEDED
    # build_a and build_b are a parallel batch after design.
    assert plan.estimate.parallel_batches[1] == ("build_a", "build_b")
    assert plan.estimate.max_parallelism == 2

    # Full causal trace is in the durable log under one correlation id.
    trace = await runtime.events.correlation(result.run_id)
    names = [e.name for e in trace]
    assert names[0] == AutonomyEvents.RUN_STARTED
    assert names[-1] == AutonomyEvents.RUN_COMPLETED
    assert names.count(AutonomyEvents.TASK_COMPLETED) == 4

    # Learning captured four outcomes and can be asked for recommendations.
    assert runtime.learning.sample_count == 4


# -- cancellation mid-parallel-wave rolls back everything completed -------------

async def test_cancel_after_first_task_rolls_back_completed() -> None:
    # A linear chain, one worker: deterministic — after the first task
    # completes we cancel, so exactly the completed prefix is rolled back.
    specs = [
        TaskSpec("t0", "x", TaskClass.CODE_GENERATION),
        TaskSpec("t1", "x", TaskClass.CODE_GENERATION, depends_on=("t0",)),
        TaskSpec("t2", "x", TaskClass.CODE_GENERATION, depends_on=("t1",)),
    ]
    plan = await GoalPlanner(StructuredDecomposer(specs)).plan("g")
    compensated: list[str] = []
    first_done = asyncio.Event()

    async def undo(task, output):
        compensated.append(task.task_id)

    class SignallingRunner:
        def __init__(self) -> None:
            self.completed: list[str] = []

        async def run(self, context):
            self.completed.append(context.task.task_id)
            if context.task.task_id == "t0":
                first_done.set()
                await asyncio.sleep(0.1)   # hold so cancel lands before t1
            return {"task": context.task.task_id, "tokens": 10}

    runner = SignallingRunner()
    orch = AutonomousOrchestrator(
        runner, max_workers=1,
        compensations={"t0": undo, "t1": undo, "t2": undo})
    task = asyncio.ensure_future(orch.execute(plan))
    await first_done.wait()
    await asyncio.sleep(0.01)
    orch.cancel()
    result = await task
    assert result.status is ExecutionStatus.ROLLED_BACK
    completed = [tid for tid, o in result.outcomes.items()
                 if o.status == "succeeded"]
    assert completed == ["t0"]
    assert compensated == ["t0"]
    assert "t2" not in runner.completed


# -- pause holds the line, resume finishes --------------------------------------

async def test_pause_resume_across_a_diamond() -> None:
    specs = [
        TaskSpec("root", "r", TaskClass.CODE_GENERATION),
        TaskSpec("a", "a", TaskClass.CODE_GENERATION, depends_on=("root",)),
        TaskSpec("b", "b", TaskClass.CODE_GENERATION, depends_on=("root",)),
        TaskSpec("join", "j", TaskClass.CODE_REVIEW, depends_on=("a", "b")),
    ]
    plan = await GoalPlanner(StructuredDecomposer(specs)).plan("g")
    runner = RecordingRunner(delay=0.02)
    orch = AutonomousOrchestrator(runner, max_workers=4)
    run = asyncio.ensure_future(orch.execute(plan))
    await asyncio.sleep(0.01)
    orch.pause()
    await asyncio.sleep(0.05)
    during_pause = len(runner.order)
    orch.resume()
    result = await run
    assert result.status is ExecutionStatus.SUCCEEDED
    assert during_pause < 4
    assert runner.order[-1] == "join"


# -- durable recovery: a saved run reloads with full fidelity -------------------

async def test_run_state_recovers_from_durable_store(tmp_path) -> None:
    runs = SqliteRunStore(tmp_path / "runs.db")
    plan = await GoalPlanner(StructuredDecomposer([
        TaskSpec("a", "a", TaskClass.CODE_GENERATION),
        TaskSpec("b", "b", TaskClass.CODE_GENERATION, depends_on=("a",)),
    ])).plan("g")
    result = await AutonomousOrchestrator(RecordingRunner(), runs=runs).execute(plan)

    # A fresh store over the same file reconstructs the finished run.
    reopened = SqliteRunStore(tmp_path / "runs.db")
    recovered = await reopened.load(result.run_id)
    assert recovered.status.value == "succeeded"
    assert recovered.steps["b"].status.value == "succeeded"
    assert recovered.steps["a"].output["task"] == "a"


# -- budget pre-check refuses a task that would blow the ceiling ----------------

async def test_budget_precheck_refuses_before_overspending() -> None:
    specs = [TaskSpec(f"t{i}", "x", TaskClass.CODE_GENERATION,
                      output_tokens=1000) for i in range(3)]
    plan = await GoalPlanner(StructuredDecomposer(specs)).plan("g")
    # Ceiling admits the first task (3000 tokens) but the second would exceed.
    budget = ResourceBudget(token_ceiling=3500)
    runner = RecordingRunner(tokens=3000)
    result = await AutonomousOrchestrator(
        runner, max_workers=1, budget=budget).execute(plan)
    assert result.status is ExecutionStatus.FAILED
    assert "budget" in result.failure_reason
    assert len(runner.order) == 1


# -- declarative workflow with loop + branch + approval, executed ---------------

async def test_declarative_pipeline_with_loop_and_branch_executes() -> None:
    definition = WorkflowDefinition(
        name="ci",
        variables={"services": ["invoices", "billing"], "deploy": True},
        steps=[
            {"id": "lint", "description": "lint", "task_class": "code_review"},
            {"id": "test", "description": "test {svc}", "for_each": "services",
             "loop_var": "svc", "depends_on": ["lint"]},
            {"id": "release", "description": "release", "depends_on": ["test"],
             "when": "deploy", "approval": True, "risk": "high"},
        ],
    )
    runtime = AutonomyRuntime(RecordingRunner())
    compiled, result = await runtime.run_workflow(definition)
    assert result.status is ExecutionStatus.SUCCEEDED
    ids = [t.task_id for t in compiled.plan.tasks]
    assert ids == ["lint", "test-0", "test-1", "release"]
    # release depends on both test iterations (fan-in).
    assert set(compiled.plan.task("release").depends_on) == {"test-0", "test-1"}
    assert compiled.approvals == ("release",)


async def test_declarative_pipeline_branch_excluded() -> None:
    definition = WorkflowDefinition(
        name="ci",
        variables={"services": ["one"], "deploy": False},
        steps=[
            {"id": "test", "description": "test {svc}", "for_each": "services",
             "loop_var": "svc"},
            {"id": "release", "description": "release", "depends_on": ["test"],
             "when": "deploy"},
        ],
    )
    compiled = await compile_workflow(definition)
    assert "release" in compiled.skipped
    assert [t.task_id for t in compiled.plan.tasks] == ["test-0"]


# -- events: filtering the durable log by category ------------------------------

async def test_event_log_category_and_since_filters(tmp_path) -> None:
    from datetime import UTC, datetime

    from jeevs.autonomy import autonomy_event
    kv = SqliteKeyValueStore(tmp_path / "kv.db")
    log = EventLog(kv)
    before = datetime.now(UTC)
    await log.append(autonomy_event(AutonomyEvents.TASK_STARTED,
                                    category=EventCategory.WORKFLOW))
    await log.append(autonomy_event(AutonomyEvents.PROVIDER_FAILURE,
                                    category=EventCategory.RESOURCE))
    workflow_events = await log.replay(category="workflow")
    assert [e.name for e in workflow_events] == [AutonomyEvents.TASK_STARTED]
    resource_events = await log.replay(category="resource")
    assert [e.name for e in resource_events] == [AutonomyEvents.PROVIDER_FAILURE]
    assert len(await log.replay(since=before)) == 2


# -- learning drives a routing recommendation from real run history -------------

async def test_learning_recommends_from_accumulated_runs() -> None:
    runtime = AutonomyRuntime(RecordingRunner())
    specs = [TaskSpec("t", "x", TaskClass.SUMMARIZATION)]
    for _ in range(6):
        await runtime.run_goal("g", StructuredDecomposer(specs))
    rec = runtime.learning.recommend_retry("summarization")
    assert rec.confidence == "high"
    assert rec.evidence["samples"] == 6


# -- memory tier integration through the runtime --------------------------------

async def test_runtime_memory_tiers(tmp_path) -> None:
    runtime = AutonomyRuntime(
        RecordingRunner(),
        memory_store=InMemoryMemoryStore(),
        runs=SqliteRunStore(tmp_path / "runs.db"),
    )
    assert runtime.memory is not None
    await runtime.memory.remember_fact("proj", "uses keyset pagination")
    await runtime.memory.remember_turn("sess", "user", "add pagination")
    facts = await runtime.memory.project_memory("proj")
    convo = await runtime.memory.conversation("sess")
    assert len(facts) == 1 and len(convo) == 1
    summary = await runtime.memory.summarize("proj")
    assert summary.record_count == 1


async def test_high_risk_plan_prioritises_and_reports_risk() -> None:
    specs = [
        TaskSpec("safe", "x", TaskClass.CODE_GENERATION, risk=RiskLevel.LOW),
        TaskSpec("danger", "x", TaskClass.CODE_GENERATION,
                 risk=RiskLevel.CRITICAL),
    ]
    plan = await GoalPlanner(StructuredDecomposer(specs)).plan("g")
    assert plan.estimate.peak_risk is RiskLevel.CRITICAL
    runner = RecordingRunner()
    result = await AutonomousOrchestrator(runner, max_workers=1).execute(plan)
    assert result.status is ExecutionStatus.SUCCEEDED
    # Critical-risk task runs first (priority).
    assert runner.order[0] == "danger"


@pytest.mark.parametrize("workers", [1, 2, 8])
async def test_same_result_across_worker_counts(workers) -> None:
    specs = [
        TaskSpec("a", "a", TaskClass.CODE_GENERATION),
        TaskSpec("b", "b", TaskClass.CODE_GENERATION, depends_on=("a",)),
        TaskSpec("c", "c", TaskClass.CODE_GENERATION, depends_on=("a",)),
        TaskSpec("d", "d", TaskClass.CODE_REVIEW, depends_on=("b", "c")),
    ]
    plan = await GoalPlanner(StructuredDecomposer(specs)).plan("g")
    result = await AutonomousOrchestrator(
        RecordingRunner(), max_workers=workers).execute(plan)
    assert result.status is ExecutionStatus.SUCCEEDED
    assert set(result.outcomes) == {"a", "b", "c", "d"}
    assert all(o.status == "succeeded" for o in result.outcomes.values())
