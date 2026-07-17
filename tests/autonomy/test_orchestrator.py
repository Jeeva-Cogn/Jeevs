"""The autonomous orchestrator: graph, parallelism, cancel, pause/resume,

rollback, timeout, retry, budget, priority."""

import asyncio

import pytest

from jeevs.autonomy import (
    AutonomousOrchestrator,
    ExecutionStatus,
    GoalPlanner,
    OrchestratorError,
    ResourceBudget,
    StructuredDecomposer,
    TaskContext,
    TaskSpec,
)
from jeevs.autonomy.events import AutonomyEvents, EventLog
from jeevs.events import EventBus
from jeevs.governance import RiskLevel
from jeevs.persistence import SqliteKeyValueStore, SqliteRunStore
from jeevs.routing import TaskClass


def linear_specs() -> list[TaskSpec]:
    return [
        TaskSpec("a", "task a", TaskClass.CODE_GENERATION),
        TaskSpec("b", "task b", TaskClass.CODE_GENERATION, depends_on=("a",)),
        TaskSpec("c", "task c", TaskClass.CODE_REVIEW, depends_on=("b",)),
    ]


def diamond_specs() -> list[TaskSpec]:
    return [
        TaskSpec("root", "root", TaskClass.DEEP_REASONING),
        TaskSpec("left", "left", TaskClass.CODE_GENERATION, depends_on=("root",)),
        TaskSpec("right", "right", TaskClass.CODE_GENERATION, depends_on=("root",)),
        TaskSpec("join", "join", TaskClass.CODE_REVIEW,
                 depends_on=("left", "right")),
    ]


async def plan_for(specs):
    return await GoalPlanner(StructuredDecomposer(specs)).plan("goal")


class RecordingRunner:
    """Runs each task, recording order and concurrency; scriptable output."""

    def __init__(self, *, fail: dict[str, int] | None = None,
                 delay: float = 0.0, tokens: int = 100) -> None:
        self.order: list[str] = []
        self.attempts: dict[str, int] = {}
        self._fail = dict(fail or {})           # task_id -> times to fail
        self._delay = delay
        self._tokens = tokens
        self.active = 0
        self.max_active = 0

    async def run(self, context: TaskContext) -> dict:
        self.active += 1
        self.max_active = max(self.max_active, self.active)
        try:
            task_id = context.task.task_id
            self.attempts[task_id] = self.attempts.get(task_id, 0) + 1
            if self._delay:
                await asyncio.sleep(self._delay)
            if self._fail.get(task_id, 0) >= self.attempts[task_id]:
                raise RuntimeError(f"scripted failure on {task_id}")
            self.order.append(task_id)
            return {"task": task_id, "tokens": self._tokens}
        finally:
            self.active -= 1


async def test_linear_graph_executes_in_order() -> None:
    runner = RecordingRunner()
    orch = AutonomousOrchestrator(runner, max_workers=4)
    result = await orch.execute(await plan_for(linear_specs()))
    assert result.status is ExecutionStatus.SUCCEEDED
    assert runner.order == ["a", "b", "c"]
    assert result.tokens_spent == 300


async def test_parallel_tasks_run_concurrently() -> None:
    runner = RecordingRunner(delay=0.02)
    orch = AutonomousOrchestrator(runner, max_workers=4)
    result = await orch.execute(await plan_for(diamond_specs()))
    assert result.status is ExecutionStatus.SUCCEEDED
    # left and right have no interdependency → observed concurrently.
    assert runner.max_active >= 2
    assert runner.order[0] == "root"
    assert runner.order[-1] == "join"


async def test_max_workers_bounds_concurrency() -> None:
    specs = [TaskSpec(f"t{i}", "x", TaskClass.CODE_GENERATION) for i in range(6)]
    runner = RecordingRunner(delay=0.02)
    orch = AutonomousOrchestrator(runner, max_workers=2)
    result = await orch.execute(await plan_for(specs))
    assert result.status is ExecutionStatus.SUCCEEDED
    assert runner.max_active <= 2


async def test_retry_then_success() -> None:
    runner = RecordingRunner(fail={"a": 1})     # fail once, then succeed
    plan = await plan_for([TaskSpec("a", "x", TaskClass.CODE_GENERATION,
                                    risk=RiskLevel.MEDIUM)])
    result = await AutonomousOrchestrator(runner).execute(plan)
    assert result.status is ExecutionStatus.SUCCEEDED
    assert runner.attempts["a"] == 2
    assert result.outcomes["a"].attempts == 2


async def test_failure_after_exhausting_retries_fails_run() -> None:
    runner = RecordingRunner(fail={"b": 99})
    result = await AutonomousOrchestrator(runner).execute(
        await plan_for(linear_specs()))
    assert result.status is ExecutionStatus.FAILED
    assert "task 'b' failed" in result.failure_reason
    # c depends on the failed b → never ran.
    assert "c" not in runner.order


async def test_timeout_fails_the_task() -> None:
    runner = RecordingRunner(delay=1.0)
    plan = await plan_for([TaskSpec("slow", "x", TaskClass.CODE_GENERATION)])
    orch = AutonomousOrchestrator(runner, default_timeout_seconds=0.05)
    result = await orch.execute(plan)
    assert result.status is ExecutionStatus.FAILED
    assert "slow" in result.failure_reason


async def test_cancellation_stops_new_dispatch() -> None:
    runner = RecordingRunner(delay=0.05)
    plan = await plan_for(linear_specs())
    orch = AutonomousOrchestrator(runner, max_workers=1)
    task = asyncio.ensure_future(orch.execute(plan))
    await asyncio.sleep(0.02)
    orch.cancel()
    result = await task
    assert result.status in (ExecutionStatus.CANCELLED,
                             ExecutionStatus.ROLLED_BACK)
    # Not all three tasks completed.
    assert len(runner.order) < 3


async def test_pause_and_resume() -> None:
    runner = RecordingRunner(delay=0.02)
    plan = await plan_for(linear_specs())
    orch = AutonomousOrchestrator(runner, max_workers=1)
    task = asyncio.ensure_future(orch.execute(plan))
    await asyncio.sleep(0.01)
    orch.pause()
    assert orch.paused
    await asyncio.sleep(0.05)
    paused_count = len(runner.order)
    orch.resume()
    result = await task
    assert result.status is ExecutionStatus.SUCCEEDED
    assert len(runner.order) == 3
    assert paused_count < 3


async def test_rollback_compensates_completed_tasks_in_reverse() -> None:
    runner = RecordingRunner(fail={"c": 99})    # c fails after a, b succeed
    compensated: list[str] = []

    async def undo(task, output):
        compensated.append(task.task_id)

    orch = AutonomousOrchestrator(
        runner, compensations={"a": undo, "b": undo})
    result = await orch.execute(await plan_for(linear_specs()))
    assert result.status is ExecutionStatus.ROLLED_BACK
    # a and b completed → compensated in reverse completion order.
    assert compensated == ["b", "a"]
    assert result.rolled_back == ("b", "a")
    assert result.outcomes["a"].compensated is True


async def test_no_compensations_means_plain_failure() -> None:
    runner = RecordingRunner(fail={"c": 99})
    result = await AutonomousOrchestrator(runner).execute(
        await plan_for(linear_specs()))
    assert result.status is ExecutionStatus.FAILED
    assert result.rolled_back == ()


async def test_resource_budget_stops_the_run() -> None:
    specs = [TaskSpec(f"t{i}", "x", TaskClass.CODE_GENERATION) for i in range(5)]
    runner = RecordingRunner(tokens=1000)
    budget = ResourceBudget(token_ceiling=2500)
    orch = AutonomousOrchestrator(runner, max_workers=1, budget=budget)
    result = await orch.execute(await plan_for(specs))
    assert result.status is ExecutionStatus.FAILED
    assert "budget" in result.failure_reason
    # Stopped before running all five.
    assert len(runner.order) < 5


async def test_priority_orders_ready_tasks() -> None:
    # Three independent tasks with distinct risk; higher risk runs first.
    specs = [
        TaskSpec("low", "x", TaskClass.CODE_GENERATION, risk=RiskLevel.LOW),
        TaskSpec("crit", "x", TaskClass.CODE_GENERATION, risk=RiskLevel.CRITICAL),
        TaskSpec("med", "x", TaskClass.CODE_GENERATION, risk=RiskLevel.MEDIUM),
    ]
    runner = RecordingRunner()
    orch = AutonomousOrchestrator(runner, max_workers=1)   # serial → order visible
    result = await orch.execute(await plan_for(specs))
    assert result.status is ExecutionStatus.SUCCEEDED
    assert runner.order == ["crit", "med", "low"]


async def test_events_and_durable_run_state(tmp_path) -> None:
    bus = EventBus()
    log = EventLog(SqliteKeyValueStore(tmp_path / "kv.db"))
    log.attach(bus)
    runs = SqliteRunStore(tmp_path / "runs.db")
    runner = RecordingRunner()
    orch = AutonomousOrchestrator(runner, bus=bus, runs=runs)
    result = await orch.execute(await plan_for(linear_specs()))
    assert result.status is ExecutionStatus.SUCCEEDED

    # Run state persisted durably.
    saved = await runs.load(result.run_id)
    assert saved.status.value == "succeeded"
    # Events captured to the durable log.
    names = {e.name for e in await log.replay()}
    assert AutonomyEvents.RUN_STARTED in names
    assert AutonomyEvents.TASK_COMPLETED in names
    assert AutonomyEvents.RUN_COMPLETED in names


async def test_max_workers_must_be_positive() -> None:
    with pytest.raises(OrchestratorError):
        AutonomousOrchestrator(RecordingRunner(), max_workers=0)
