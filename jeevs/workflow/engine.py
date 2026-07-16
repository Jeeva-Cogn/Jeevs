"""Workflow engine — typed, resumable multi-step execution.

A workflow is the OS's unit of delivered work: a directed acyclic graph of
steps with explicit dependencies, budgets, and gates. Workflows are *data*
(:class:`WorkflowSpec`), not code — they can be stored, diffed, replayed, and
(in Phase 2) authored by Prime from a user request.

Execution contract:

- A step becomes runnable when every dependency is ``SUCCEEDED``.
- Each step runs inside ``PRE_STEP``/``POST_STEP`` hooks, charges the token
  ledger, and emits ``workflow.step.*`` events.
- ``gate`` names a quality gate (jeevs.quality) that must pass before the
  step counts as succeeded; a failed gate sends the step to ``FAILED`` with
  the gate report attached.
- Failed steps retry up to ``max_retries``; a step that exhausts retries
  fails the run unless it is marked ``optional``.
- Every state transition is persisted before it is acted on, so a crashed
  run resumes from the last recorded state instead of restarting.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Protocol

from jeevs.routing import TaskClass


class StepStatus(StrEnum):
    PENDING = "pending"
    READY = "ready"          # dependencies satisfied, awaiting a slot
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    SKIPPED = "skipped"      # optional step whose dependencies failed
    BLOCKED = "blocked"      # vetoed by governance/hooks; needs escalation


class RunStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    AWAITING_APPROVAL = "awaiting_approval"  # paused on a governance escalation


@dataclass(frozen=True, slots=True)
class StepSpec:
    """Declaration of one unit of work inside a workflow."""

    step_id: str
    description: str                 # what "done" means, in plain language
    task_class: TaskClass            # what the router needs to know
    depends_on: tuple[str, ...] = ()
    gate: str | None = None          # quality gate that must pass
    token_budget: int | None = None  # None = inherit from workflow config
    max_retries: int = 2
    optional: bool = False


@dataclass(frozen=True, slots=True)
class WorkflowSpec:
    """A validated, executable plan."""

    name: str
    steps: tuple[StepSpec, ...]
    description: str = ""

    def validate(self) -> None:
        """Reject duplicate ids, unknown dependencies, and cycles."""
        ids = [s.step_id for s in self.steps]
        if len(ids) != len(set(ids)):
            raise ValueError(f"workflow {self.name!r}: duplicate step ids")
        known = set(ids)
        for step in self.steps:
            missing = set(step.depends_on) - known
            if missing:
                raise ValueError(
                    f"workflow {self.name!r}: step {step.step_id!r} depends on "
                    f"unknown steps {sorted(missing)}"
                )
        # Kahn's algorithm: if a topological order can't consume every step,
        # the remainder forms a cycle.
        remaining = {s.step_id: set(s.depends_on) for s in self.steps}
        while True:
            ready = [sid for sid, deps in remaining.items() if not deps]
            if not ready:
                break
            for sid in ready:
                del remaining[sid]
                for deps in remaining.values():
                    deps.discard(sid)
        if remaining:
            raise ValueError(
                f"workflow {self.name!r}: dependency cycle among {sorted(remaining)}"
            )


@dataclass(slots=True)
class StepState:
    spec: StepSpec
    status: StepStatus = StepStatus.PENDING
    attempts: int = 0
    output: dict[str, Any] = field(default_factory=dict)
    failure_reason: str = ""


@dataclass(slots=True)
class WorkflowRun:
    """Mutable execution state of one workflow instance."""

    spec: WorkflowSpec
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    status: RunStatus = RunStatus.CREATED
    steps: dict[str, StepState] = field(default_factory=dict)
    started_at: datetime | None = None
    finished_at: datetime | None = None
    correlation_id: str | None = None

    def __post_init__(self) -> None:
        if not self.steps:
            self.steps = {s.step_id: StepState(s) for s in self.spec.steps}

    def runnable_steps(self) -> list[StepState]:
        """Steps whose dependencies have all succeeded."""
        runnable = []
        for state in self.steps.values():
            if state.status not in (StepStatus.PENDING, StepStatus.READY):
                continue
            deps = (self.steps[d] for d in state.spec.depends_on)
            if all(d.status is StepStatus.SUCCEEDED for d in deps):
                runnable.append(state)
        return runnable


class StepExecutor(Protocol):
    """Executes one step. In Phase 1 this is the seam where implementations

    plug in; in Phase 2 specialist agents implement it."""

    async def execute(self, run: WorkflowRun, step: StepState) -> dict[str, Any]:
        """Perform the step and return its output payload. Raising marks the

        attempt failed; the engine owns retry and gate logic."""
        ...


class RunStore(Protocol):
    """Persistence for run state; every transition is saved before acted on."""

    async def save(self, run: WorkflowRun) -> None: ...

    async def load(self, run_id: str) -> WorkflowRun: ...

    async def list_active(self) -> list[str]: ...


def utcnow() -> datetime:
    return datetime.now(UTC)
