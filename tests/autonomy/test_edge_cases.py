"""Edge cases and untested branches across the autonomy modules."""

from datetime import UTC, datetime, timedelta

import pytest

from jeevs.autonomy import (
    AutonomousOrchestrator,
    ExecutionStatus,
    GoalPlanner,
    Marketplace,
    MarketplaceMetadata,
    MemoryManager,
    PluginPackage,
    RetryStrategy,
    SemVer,
    StructuredDecomposer,
    TaskSpec,
    TelemetryCollector,
    WorkflowBuilder,
    default_retry,
    safe_eval,
    verify_package,
)
from jeevs.autonomy.events import AutonomyEvents, EventLog, autonomy_event
from jeevs.autonomy.planner import PlanValidationError
from jeevs.governance import RiskLevel
from jeevs.memory import InMemoryMemoryStore, MemoryKind, MemoryRecord
from jeevs.persistence import InMemoryKeyValueStore
from jeevs.plugins import PluginManifest
from jeevs.routing import TaskClass
from tests.autonomy.test_orchestrator import RecordingRunner

# -- planner --------------------------------------------------------------------

def test_retry_strategy_backoff_curve() -> None:
    strat = RetryStrategy(max_attempts=4, base_delay_seconds=1.0, backoff=2.0)
    assert strat.delay_for(1) == 1.0
    assert strat.delay_for(2) == 2.0
    assert strat.delay_for(3) == 4.0


def test_default_retry_medium_and_low() -> None:
    assert default_retry(TaskClass.CODE_GENERATION, RiskLevel.MEDIUM).max_attempts == 3
    assert default_retry(TaskClass.CODE_GENERATION, RiskLevel.LOW).max_attempts == 2


async def test_single_task_plan_has_one_batch() -> None:
    plan = await GoalPlanner(StructuredDecomposer(
        [TaskSpec("only", "x", TaskClass.CLASSIFICATION)])).plan("g")
    assert plan.estimate.parallel_batches == (("only",),)
    assert plan.estimate.max_parallelism == 1
    assert plan.estimate.wall_clock_seconds == plan.estimate.sequential_seconds


async def test_replan_reestimates_remaining() -> None:
    specs = [
        TaskSpec("a", "x", TaskClass.DEEP_REASONING),
        TaskSpec("b", "x", TaskClass.CODE_GENERATION, depends_on=("a",)),
    ]
    planner = GoalPlanner(StructuredDecomposer(specs))
    plan = await planner.plan("g")
    revised = planner.replan(plan, completed=["a"])
    assert revised.estimate.total_tokens == plan.task("b").total_tokens
    assert [t.task_id for t in revised.tasks] == ["b"]


async def test_workflow_duplicate_step_ids_caught_at_plan() -> None:
    from jeevs.autonomy import WorkflowDefinition, compile_workflow
    definition = WorkflowDefinition(
        name="w",
        variables={"xs": ["a", "a"]},        # loop makes scan-0, scan-1 (ok)
        steps=[{"id": "scan", "description": "s {x}", "for_each": "xs",
                "loop_var": "x"}])
    compiled = await compile_workflow(definition)
    assert len(compiled.plan.tasks) == 2


async def test_plain_duplicate_task_ids_rejected() -> None:
    with pytest.raises(PlanValidationError, match="duplicate"):
        await GoalPlanner(StructuredDecomposer([
            TaskSpec("x", "a", TaskClass.CODE_GENERATION),
            TaskSpec("x", "b", TaskClass.CODE_GENERATION),
        ])).plan("g")


# -- orchestrator ---------------------------------------------------------------

async def test_custom_priority_function() -> None:
    specs = [
        TaskSpec("first", "x", TaskClass.CODE_GENERATION),
        TaskSpec("second", "x", TaskClass.CODE_GENERATION),
    ]
    plan = await GoalPlanner(StructuredDecomposer(specs)).plan("g")
    runner = RecordingRunner()
    # Priority by reverse id so "second" outranks "first".
    orch = AutonomousOrchestrator(
        runner, max_workers=1, priority=lambda t: 1 if t.task_id == "second" else 0)
    await orch.execute(plan)
    assert runner.order == ["second", "first"]


async def test_orchestrator_without_bus_or_runs() -> None:
    plan = await GoalPlanner(StructuredDecomposer(
        [TaskSpec("a", "x", TaskClass.CODE_GENERATION)])).plan("g")
    result = await AutonomousOrchestrator(RecordingRunner()).execute(plan)
    assert result.status is ExecutionStatus.SUCCEEDED


async def test_result_helper_succeeded() -> None:
    plan = await GoalPlanner(StructuredDecomposer(
        [TaskSpec("a", "x", TaskClass.CODE_GENERATION)])).plan("g")
    result = await AutonomousOrchestrator(RecordingRunner()).execute(plan)
    assert result.succeeded() is True


# -- events ---------------------------------------------------------------------

async def test_empty_event_log() -> None:
    log = EventLog(InMemoryKeyValueStore())
    assert await log.count() == 0
    assert await log.replay() == []


async def test_event_log_limit_and_after_combined() -> None:
    log = EventLog(InMemoryKeyValueStore())
    for _ in range(10):
        await log.append(autonomy_event(AutonomyEvents.TASK_STARTED))
    page = await log.replay(after_sequence=2, limit=3)
    assert [e.sequence for e in page] == [3, 4, 5]


# -- telemetry ------------------------------------------------------------------

def test_run_and_latency_recording() -> None:
    tel = TelemetryCollector()
    tel.record_run(2.5, outcome="succeeded")
    tel.record_latency(0.3, operation="plan")
    hist = tel.metrics.snapshot()["histograms"]
    assert hist["autonomy.run_duration.seconds{outcome=succeeded}"]["count"] == 1
    assert hist["autonomy.task_latency.seconds{operation=plan}"]["count"] == 1


def test_cache_hit_rate_only_misses() -> None:
    tel = TelemetryCollector()
    tel.record_cache(hit=False)
    tel.record_cache(hit=False)
    assert tel.cache_hit_rate() == 0.0


# -- marketplace ----------------------------------------------------------------

def test_semver_str_roundtrip() -> None:
    assert str(SemVer.parse("2.3.4")) == "2.3.4"


def test_verify_package_malformed_signature() -> None:
    pkg = PluginPackage(
        manifest=PluginManifest(id="git-tools", name="G", version="1.0.0",
                                description="d", entry_point="g.main",
                                capabilities=["tools"]),
        metadata=MarketplaceMetadata(author="a", license="MIT",
                                     signature="not-hex"))
    assert verify_package(pkg, "also-not-hex") is False


def test_marketplace_resolve_empty() -> None:
    result = Marketplace().resolve()
    assert result.ok
    assert result.order == ()


# -- memory ---------------------------------------------------------------------

async def test_memory_recall_min_confidence() -> None:
    store = InMemoryMemoryStore()
    await store.write(MemoryRecord(kind=MemoryKind.SEMANTIC, subject="s",
                                   content="low", source="t", confidence=0.3))
    await store.write(MemoryRecord(kind=MemoryKind.SEMANTIC, subject="s",
                                   content="high", source="t", confidence=0.9))
    manager = MemoryManager(store)
    hits = await manager.recall("", subject="s", kinds=(MemoryKind.SEMANTIC,),
                                min_confidence=0.5)
    assert [h.content for h in hits] == ["high"]


async def test_memory_expire_with_explicit_now() -> None:
    store = InMemoryMemoryStore()
    await store.write(MemoryRecord(
        kind=MemoryKind.EPISODIC, subject="s", content="c", source="t",
        tags=("short-term", "task"),
        created_at=datetime(2020, 1, 1, tzinfo=UTC)))
    manager = MemoryManager(store)
    removed = await manager.expire(
        "s", older_than=timedelta(days=1),
        now=datetime(2020, 1, 3, tzinfo=UTC))
    assert removed == 1


# -- workflows: safe_eval arithmetic --------------------------------------------

def test_safe_eval_arithmetic_and_membership() -> None:
    v = {"n": 10, "names": ["a", "b"]}
    assert safe_eval("n % 3", v) == 1
    assert safe_eval("n // 3", v) == 3
    assert safe_eval("'a' in names", v) is True
    assert safe_eval("'z' not in names", v) is True
    assert safe_eval("not (n > 20)", v) is True


def test_workflow_builder_carries_schedule() -> None:
    definition = (WorkflowBuilder("nightly", schedule="@daily")
                  .step("run", "run it").build())
    assert definition.schedule == "@daily"


# -- runtime / events catalog ---------------------------------------------------

async def test_runtime_run_plan_directly() -> None:
    from jeevs.autonomy import AutonomyRuntime
    plan = await GoalPlanner(StructuredDecomposer(
        [TaskSpec("a", "x", TaskClass.CODE_GENERATION)])).plan("g")
    runtime = AutonomyRuntime(RecordingRunner())
    result = await runtime.run_plan(plan)
    assert result.status is ExecutionStatus.SUCCEEDED
    assert runtime.learning.sample_count == 1


def test_autonomy_events_catalog_is_namespaced_and_unique() -> None:
    from jeevs.autonomy import all_autonomy_events
    names = list(all_autonomy_events())
    assert len(names) == len(set(names))          # unique
    assert all(n.startswith("autonomy.") for n in names)
    assert AutonomyEvents.RUN_CANCELLED in names


async def test_orchestrator_emits_failure_events() -> None:
    from jeevs.autonomy import AutonomyRuntime
    runtime = AutonomyRuntime(
        RecordingRunner(fail={"a": 99}),
        kv=InMemoryKeyValueStore())
    plan = await GoalPlanner(StructuredDecomposer(
        [TaskSpec("a", "x", TaskClass.CODE_GENERATION, risk=RiskLevel.LOW)])
    ).plan("g")
    await runtime.run_plan(plan)
    names = {e["name"] for e in await runtime.replay_events()}
    assert AutonomyEvents.TASK_FAILED in names


async def test_plan_cost_scales_with_tokens() -> None:
    cheap = await GoalPlanner(StructuredDecomposer(
        [TaskSpec("a", "x", TaskClass.CLASSIFICATION, output_tokens=500)])
    ).plan("g")
    dear = await GoalPlanner(StructuredDecomposer(
        [TaskSpec("a", "x", TaskClass.DEEP_REASONING, output_tokens=5000)])
    ).plan("g")
    assert dear.estimate.total_cost_units > cheap.estimate.total_cost_units
