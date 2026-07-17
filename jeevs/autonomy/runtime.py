"""AutonomyRuntime — the composition root of the autonomous layer.

Phase 5's modules are deliberately small and independently testable; this is
where they become one autonomous operating loop, the way ``JeevsPlatform``
is the composition root for the Phase 4 control plane. One object owns the
durable event log, telemetry, the learning engine, an optional tiered memory
manager, and the orchestrator, and offers two entry points:

- :meth:`run_goal` — decompose a goal into an executable plan and run it,
  recording each task's outcome into the learning engine and streaming
  events to the durable log.
- :meth:`run_workflow` — compile a declarative workflow definition and run
  it the same way.

It composes only public seams; no frozen contract is touched. Model-backed
decomposition and real task execution are injected — the runtime never fakes
either: with no decomposer/model a goal cannot be planned (explicit error),
and tasks are run by the injected runner.
"""

from __future__ import annotations

from typing import Any

from jeevs.autonomy.events import EventLog
from jeevs.autonomy.learning import ExecutionOutcome, LearningEngine
from jeevs.autonomy.memory import MemoryManager
from jeevs.autonomy.orchestrator import (
    AutonomousOrchestrator,
    ExecutionResult,
    ResourceBudget,
    TaskRunner,
)
from jeevs.autonomy.planner import AutonomousPlan, Decomposer, GoalPlanner
from jeevs.autonomy.telemetry import TelemetryCollector
from jeevs.autonomy.workflows import (
    CompiledWorkflow,
    WorkflowDefinition,
    compile_workflow,
)
from jeevs.events import EventBus
from jeevs.memory import MemoryStore
from jeevs.persistence import KeyValueStore
from jeevs.workflow import RunStore


class AutonomyRuntime:
    """Wires the autonomy modules into one autonomous execution loop."""

    def __init__(
        self,
        runner: TaskRunner,
        *,
        kv: KeyValueStore | None = None,
        bus: EventBus | None = None,
        memory_store: MemoryStore | None = None,
        runs: RunStore | None = None,
        max_workers: int = 4,
        default_timeout_seconds: float | None = None,
    ) -> None:
        self._runner = runner
        self.bus = bus or EventBus()
        self.telemetry = TelemetryCollector()
        self.learning = LearningEngine()
        self.events = EventLog(kv) if kv is not None else None
        if self.events is not None:
            self.events.attach(self.bus)
        self.memory = (MemoryManager(memory_store, runs)
                       if memory_store is not None else None)
        self._runs = runs
        self._max_workers = max_workers
        self._timeout = default_timeout_seconds

    def _orchestrator(self, *, budget: ResourceBudget | None,
                      compensations: dict[str, Any] | None) -> AutonomousOrchestrator:
        return AutonomousOrchestrator(
            self._runner, max_workers=self._max_workers,
            default_timeout_seconds=self._timeout, budget=budget,
            compensations=compensations, telemetry=self.telemetry,
            bus=self.bus, runs=self._runs)

    # -- entry points -----------------------------------------------------------

    async def run_goal(self, goal: str, decomposer: Decomposer, *,
                       budget: ResourceBudget | None = None,
                       compensations: dict[str, Any] | None = None
                       ) -> tuple[AutonomousPlan, ExecutionResult]:
        """Plan a goal and execute it, learning from every task outcome."""
        plan = await GoalPlanner(decomposer).plan(goal)
        result = await self._execute(plan, budget=budget,
                                     compensations=compensations)
        return plan, result

    async def run_plan(self, plan: AutonomousPlan, *,
                       budget: ResourceBudget | None = None,
                       compensations: dict[str, Any] | None = None) -> ExecutionResult:
        return await self._execute(plan, budget=budget,
                                   compensations=compensations)

    async def run_workflow(self, definition: WorkflowDefinition, *,
                           variables: dict[str, Any] | None = None,
                           budget: ResourceBudget | None = None,
                           compensations: dict[str, Any] | None = None
                           ) -> tuple[CompiledWorkflow, ExecutionResult]:
        compiled = await compile_workflow(definition, variables=variables)
        result = await self._execute(compiled.plan, budget=budget,
                                     compensations=compensations)
        return compiled, result

    async def _execute(self, plan: AutonomousPlan, *,
                       budget: ResourceBudget | None,
                       compensations: dict[str, Any] | None) -> ExecutionResult:
        orchestrator = self._orchestrator(budget=budget,
                                          compensations=compensations)
        result = await orchestrator.execute(plan)
        self._learn(plan, result)
        return result

    def _learn(self, plan: AutonomousPlan, result: ExecutionResult) -> None:
        """Record each task's outcome into the learning engine (advisory)."""
        for task in plan.tasks:
            outcome = result.outcomes.get(task.task_id)
            if outcome is None:
                continue
            self.learning.record(ExecutionOutcome(
                task_class=task.task_class.value,
                model_id="",              # the runner chooses the model, not the plan
                provider="",
                succeeded=outcome.status == "succeeded",
                attempts=outcome.attempts,
                tokens=outcome.tokens,
                duration_seconds=outcome.duration_seconds,
            ))

    # -- observability ----------------------------------------------------------

    def snapshot(self) -> dict[str, Any]:
        """One operational view: telemetry, learning summary, event count."""
        return {
            "telemetry": self.telemetry.snapshot(),
            "learning": self.learning.summary(),
            "timeline_entries": len(self.telemetry.timeline()),
        }

    async def replay_events(self, **filters: Any) -> list[dict[str, Any]]:
        if self.events is None:
            return []
        return [e.as_dict() for e in await self.events.replay(**filters)]

    def timeline(self, *, trace_id: str | None = None) -> list[dict[str, Any]]:
        return self.telemetry.timeline(trace_id=trace_id)
