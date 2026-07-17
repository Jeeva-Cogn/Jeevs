"""Autonomous planner — a goal becomes an executable task graph.

Prime already has a planning engine that *vets and estimates* drafted work
items (:class:`jeevs.prime.PlanningEngine`). This is the complementary front
half: turning a goal into the task graph in the first place — decomposition,
dependencies, parallel identification, cost/time/risk estimation, retry
strategy — and emitting an **executable plan**, not free-form text. The plan
compiles to the frozen :class:`jeevs.workflow.WorkflowSpec`, so the workflow
engine and the autonomous orchestrator run it unchanged.

Honesty rule, load-bearing here: **decomposition is never fabricated.** A
goal is decomposed either from structure the caller already supplied
(:class:`StructuredDecomposer`) or by a real model through the frozen
cognition seam (:class:`ModelDecomposer`). With neither, the planner returns
an explicit error — it does not invent tasks. Estimates are labelled as
estimates and computed from documented heuristics (routing cost tiers,
task-class durations); they are projections, not measurements, and say so.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from jeevs.agents import CognitionError, CognitionProvider, CognitionRequest
from jeevs.governance import RiskLevel
from jeevs.routing import DEFAULT_PROFILES, TaskClass
from jeevs.workflow import StepSpec, WorkflowSpec

# Default model id per task class, used only for relative cost tiers — the
# same routing table the OS ships. This is estimation input, not a routing
# decision (the router makes the real choice at execution time).
_TASK_CLASS_MODEL = {
    TaskClass.DEEP_REASONING: "claude-opus-4-8",
    TaskClass.CODE_GENERATION: "claude-opus-4-8",
    TaskClass.CODE_REVIEW: "claude-sonnet-5",
    TaskClass.SUMMARIZATION: "claude-haiku-4-5-20251001",
    TaskClass.CLASSIFICATION: "claude-haiku-4-5-20251001",
    TaskClass.CONVERSATION: "claude-sonnet-5",
}

# Heuristic base seconds per task class (a projection of wall-clock effort,
# not a measurement) plus a per-1k-output-token increment.
_TASK_CLASS_BASE_SECONDS = {
    TaskClass.DEEP_REASONING: 40.0,
    TaskClass.CODE_GENERATION: 30.0,
    TaskClass.CODE_REVIEW: 20.0,
    TaskClass.SUMMARIZATION: 8.0,
    TaskClass.CLASSIFICATION: 5.0,
    TaskClass.CONVERSATION: 10.0,
}
_SECONDS_PER_1K_OUTPUT = 6.0


@dataclass(frozen=True, slots=True)
class RetryStrategy:
    """A per-task retry policy, generated from its risk and task class."""

    max_attempts: int
    base_delay_seconds: float
    backoff: float                      # multiplier per attempt
    jitter: bool = True

    def delay_for(self, attempt: int) -> float:
        """Backoff delay before ``attempt`` (1-indexed retry number)."""
        return self.base_delay_seconds * (self.backoff ** max(0, attempt - 1))


@dataclass(frozen=True, slots=True)
class PlannedTask:
    """One node of the executable task graph."""

    task_id: str
    description: str
    task_class: TaskClass
    depends_on: tuple[str, ...] = ()
    specialist_id: str = ""
    context_tokens: int = 2_000
    output_tokens: int = 1_000
    risk: RiskLevel = RiskLevel.MEDIUM
    gate: str | None = None
    retry: RetryStrategy | None = None

    @property
    def total_tokens(self) -> int:
        return self.context_tokens + self.output_tokens

    @property
    def cost_tier(self) -> int:
        profile = DEFAULT_PROFILES.get(_TASK_CLASS_MODEL[self.task_class])
        return profile.cost_tier if profile else 1

    @property
    def cost_units(self) -> float:
        """Relative cost = tokens × model cost tier (the OS convention)."""
        return float(self.total_tokens * self.cost_tier)

    @property
    def estimated_seconds(self) -> float:
        base = _TASK_CLASS_BASE_SECONDS[self.task_class]
        return base + (self.output_tokens / 1000) * _SECONDS_PER_1K_OUTPUT


def default_retry(task_class: TaskClass, risk: RiskLevel) -> RetryStrategy:
    """Generate a retry strategy from task class and risk.

    Riskier and more externally-dependent work gets more attempts and a
    longer backoff; cheap classification barely retries."""
    attempts = 2
    if risk >= RiskLevel.HIGH:
        attempts = 4
    elif risk >= RiskLevel.MEDIUM:
        attempts = 3
    if task_class in (TaskClass.CLASSIFICATION, TaskClass.SUMMARIZATION):
        attempts = min(attempts, 2)
    base = 1.0 if risk < RiskLevel.HIGH else 2.0
    return RetryStrategy(max_attempts=attempts, base_delay_seconds=base,
                         backoff=2.0)


class PlanValidationError(ValueError):
    """The task graph is not executable (bad ids, unknown deps, cycles)."""


@dataclass(frozen=True, slots=True)
class PlanEstimate:
    """Aggregate projections for a plan. Estimates, not measurements."""

    total_tokens: int
    total_cost_units: float
    wall_clock_seconds: float           # critical-path (parallelism-aware)
    sequential_seconds: float           # if run strictly one-at-a-time
    peak_risk: RiskLevel
    risk_score: float                   # 0..1, weighted by tokens
    parallel_batches: tuple[tuple[str, ...], ...]
    max_parallelism: int


@dataclass(frozen=True, slots=True)
class AutonomousPlan:
    """An executable plan: the task graph plus its estimates."""

    goal: str
    tasks: tuple[PlannedTask, ...]
    estimate: PlanEstimate
    notes: tuple[str, ...] = ()

    def task(self, task_id: str) -> PlannedTask:
        for t in self.tasks:
            if t.task_id == task_id:
                return t
        raise KeyError(task_id)

    def to_workflow_spec(self, *, name: str = "autonomous-plan") -> WorkflowSpec:
        """Compile to the frozen executable workflow contract."""
        spec = WorkflowSpec(
            name=name, description=self.goal,
            steps=tuple(
                StepSpec(
                    step_id=t.task_id,
                    description=(f"[specialist:{t.specialist_id}] {t.description}"
                                 if t.specialist_id else t.description),
                    task_class=t.task_class,
                    depends_on=t.depends_on,
                    gate=t.gate,
                    token_budget=t.total_tokens,
                    max_retries=(t.retry.max_attempts - 1) if t.retry else 2,
                )
                for t in self.tasks
            ),
        )
        spec.validate()
        return spec


# -- decomposition strategies ---------------------------------------------------

@dataclass(frozen=True, slots=True)
class TaskSpec:
    """A caller-supplied task description for structured decomposition."""

    task_id: str
    description: str
    task_class: TaskClass = TaskClass.CODE_GENERATION
    depends_on: tuple[str, ...] = ()
    specialist_id: str = ""
    context_tokens: int = 2_000
    output_tokens: int = 1_000
    risk: RiskLevel = RiskLevel.MEDIUM
    gate: str | None = None


class Decomposer(Protocol):
    async def decompose(self, goal: str) -> Sequence[TaskSpec]: ...


class StructuredDecomposer:
    """Decomposition from task specs the caller already has."""

    def __init__(self, tasks: Sequence[TaskSpec]) -> None:
        self._tasks = tuple(tasks)

    async def decompose(self, goal: str) -> Sequence[TaskSpec]:
        return self._tasks


_DECOMPOSE_SYSTEM = (
    "You are the planning module of an autonomous engineering system. Given "
    "a goal, output ONLY a JSON array of tasks. Each task is an object with: "
    "id (string), description (string), task_class (one of: deep_reasoning, "
    "code_generation, code_review, summarization, classification, "
    "conversation), depends_on (array of task ids), risk (low|medium|high|"
    "critical). Return valid JSON and nothing else."
)


class ModelDecomposer:
    """Model-backed decomposition through the frozen cognition seam.

    Real generation only: the response is parsed strictly as JSON tasks;
    unusable output raises rather than being patched into fabricated tasks.
    """

    def __init__(self, cognition: CognitionProvider, *,
                 max_output_tokens: int = 2_000) -> None:
        self._cognition = cognition
        self._max_output_tokens = max_output_tokens

    async def decompose(self, goal: str) -> Sequence[TaskSpec]:
        try:
            response = await self._cognition.generate(CognitionRequest(
                purpose="decompose-goal", method=_DECOMPOSE_SYSTEM,
                work_order=goal, max_output_tokens=self._max_output_tokens,
            ))
        except CognitionError as exc:
            raise PlanValidationError(f"decomposition failed: {exc}") from exc
        return _parse_task_specs(response.content)


def _parse_task_specs(raw: str) -> list[TaskSpec]:
    text = raw.strip()
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end == -1:
        raise PlanValidationError("decomposer returned no JSON task array")
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise PlanValidationError(f"decomposer output is not valid JSON: {exc}") from exc
    if not isinstance(data, list) or not data:
        raise PlanValidationError("decomposer returned an empty task list")
    specs = []
    for i, item in enumerate(data):
        if not isinstance(item, dict) or "description" not in item:
            raise PlanValidationError(f"task {i} is not a valid task object")
        try:
            task_class = TaskClass(item.get("task_class", "code_generation"))
        except ValueError as exc:
            raise PlanValidationError(f"task {i}: {exc}") from exc
        risk_name = str(item.get("risk", "medium")).upper()
        if risk_name not in RiskLevel.__members__:
            raise PlanValidationError(f"task {i}: invalid risk {risk_name!r}")
        specs.append(TaskSpec(
            task_id=str(item.get("id", f"task-{i + 1}")),
            description=str(item["description"]),
            task_class=task_class,
            depends_on=tuple(str(d) for d in item.get("depends_on", ())),
            risk=RiskLevel[risk_name],
        ))
    return specs


# -- the planner ----------------------------------------------------------------

class GoalPlanner:
    """Turns a goal into an :class:`AutonomousPlan` via a decomposer."""

    def __init__(self, decomposer: Decomposer) -> None:
        self._decomposer = decomposer

    async def plan(self, goal: str) -> AutonomousPlan:
        specs = list(await self._decomposer.decompose(goal))
        if not specs:
            raise PlanValidationError("decomposition produced no tasks")
        tasks = tuple(self._to_task(s) for s in specs)
        _validate_graph(tasks)
        estimate = _estimate(tasks)
        notes = (
            "estimates are projections from routing cost tiers and task-class "
            "duration heuristics, not measurements",
        )
        return AutonomousPlan(goal=goal, tasks=tasks, estimate=estimate,
                              notes=notes)

    @staticmethod
    def _to_task(spec: TaskSpec) -> PlannedTask:
        return PlannedTask(
            task_id=spec.task_id, description=spec.description,
            task_class=spec.task_class, depends_on=spec.depends_on,
            specialist_id=spec.specialist_id,
            context_tokens=spec.context_tokens, output_tokens=spec.output_tokens,
            risk=spec.risk, gate=spec.gate,
            retry=default_retry(spec.task_class, spec.risk),
        )

    def replan(self, plan: AutonomousPlan, *, completed: Sequence[str],
               failed: Sequence[str] = ()) -> AutonomousPlan:
        """Dynamic replanning: drop completed tasks, keep the rest (and any

        tasks that depended on a failed task become unreachable and are
        reported), re-estimating the remainder. Deterministic and honest —
        it never invents new work; new work requires a fresh decomposition."""
        done = set(completed)
        failed_set = set(failed)
        blocked = _reachable_from(plan.tasks, failed_set)
        remaining = tuple(
            t for t in plan.tasks
            if t.task_id not in done
            and t.task_id not in failed_set
            and t.task_id not in blocked
        )
        # Prune dependencies on already-completed tasks (they are satisfied).
        rescoped = tuple(
            PlannedTask(
                task_id=t.task_id, description=t.description,
                task_class=t.task_class,
                depends_on=tuple(d for d in t.depends_on if d not in done),
                specialist_id=t.specialist_id, context_tokens=t.context_tokens,
                output_tokens=t.output_tokens, risk=t.risk, gate=t.gate,
                retry=t.retry,
            )
            for t in remaining
        )
        notes = list(plan.notes)
        if failed_set:
            notes.append(f"replanned after failures: {sorted(failed_set)}")
        if blocked:
            notes.append(f"tasks blocked by failures (unreachable): {sorted(blocked)}")
        estimate = _estimate(rescoped) if rescoped else _empty_estimate()
        return AutonomousPlan(goal=plan.goal, tasks=rescoped, estimate=estimate,
                              notes=tuple(notes))


# -- graph analysis (reuses the workflow spec's cycle rules) --------------------

def _validate_graph(tasks: Sequence[PlannedTask]) -> None:
    ids = [t.task_id for t in tasks]
    if len(ids) != len(set(ids)):
        raise PlanValidationError("duplicate task ids")
    known = set(ids)
    for t in tasks:
        missing = set(t.depends_on) - known
        if missing:
            raise PlanValidationError(
                f"task {t.task_id!r} depends on unknown tasks {sorted(missing)}")
    # Cycle detection via the same Kahn's-algorithm compilation the frozen
    # WorkflowSpec.validate() uses — build it and let it rule.
    WorkflowSpec(
        name="_validate",
        steps=tuple(StepSpec(t.task_id, t.description or "x", t.task_class,
                             depends_on=t.depends_on) for t in tasks),
    ).validate()


def parallel_batches(tasks: Sequence[PlannedTask]) -> list[tuple[str, ...]]:
    """Topological layers — tasks in a layer have no unmet dependencies and

    can run in parallel."""
    remaining = {t.task_id: set(t.depends_on) for t in tasks}
    batches: list[tuple[str, ...]] = []
    while remaining:
        ready = tuple(sorted(tid for tid, deps in remaining.items() if not deps))
        if not ready:  # pragma: no cover — _validate_graph rejects cycles first
            raise PlanValidationError("dependency cycle")
        batches.append(ready)
        for tid in ready:
            del remaining[tid]
        for deps in remaining.values():
            deps.difference_update(ready)
    return batches


def _reachable_from(tasks: Sequence[PlannedTask], roots: set[str]) -> set[str]:
    """Tasks whose dependency chain includes any root (excluding roots)."""
    by_id = {t.task_id: t for t in tasks}
    blocked: set[str] = set()
    changed = True
    while changed:
        changed = False
        for t in tasks:
            if t.task_id in roots or t.task_id in blocked:
                continue
            if any(d in roots or d in blocked for d in t.depends_on):
                blocked.add(t.task_id)
                changed = True
    return blocked & set(by_id)


def _critical_path_seconds(tasks: Sequence[PlannedTask]) -> float:
    """Longest dependency chain by estimated seconds (parallelism-aware)."""
    by_id = {t.task_id: t for t in tasks}
    memo: dict[str, float] = {}

    def longest(task_id: str) -> float:
        if task_id in memo:
            return memo[task_id]
        task = by_id[task_id]
        upstream = max((longest(d) for d in task.depends_on), default=0.0)
        memo[task_id] = upstream + task.estimated_seconds
        return memo[task_id]

    return max((longest(t.task_id) for t in tasks), default=0.0)


def _estimate(tasks: Sequence[PlannedTask]) -> PlanEstimate:
    total_tokens = sum(t.total_tokens for t in tasks)
    total_cost = sum(t.cost_units for t in tasks)
    sequential = sum(t.estimated_seconds for t in tasks)
    critical = _critical_path_seconds(tasks)
    peak_risk = max((t.risk for t in tasks), default=RiskLevel.LOW)
    # Risk score: token-weighted mean risk, normalised to CRITICAL=1.0.
    weight = total_tokens or 1
    risk_score = sum(int(t.risk) * t.total_tokens for t in tasks) / (
        weight * int(RiskLevel.CRITICAL))
    batches = tuple(parallel_batches(tasks))
    return PlanEstimate(
        total_tokens=total_tokens,
        total_cost_units=round(total_cost, 2),
        wall_clock_seconds=round(critical, 2),
        sequential_seconds=round(sequential, 2),
        peak_risk=peak_risk,
        risk_score=round(risk_score, 4),
        parallel_batches=batches,
        max_parallelism=max((len(b) for b in batches), default=0),
    )


def _empty_estimate() -> PlanEstimate:
    return PlanEstimate(
        total_tokens=0, total_cost_units=0.0, wall_clock_seconds=0.0,
        sequential_seconds=0.0, peak_risk=RiskLevel.LOW, risk_score=0.0,
        parallel_batches=(), max_parallelism=0,
    )
