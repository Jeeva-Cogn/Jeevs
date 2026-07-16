"""Resource intelligence records — versioned, measurable, complete.

One :class:`StepObservation` per executed step and one
:class:`DirectiveObservation` per directive replace bare token counts with
the full resource picture: token, context, reasoning, latency, and
execution budgets, plus model/skill/plugin usage. Records carry a schema
version so historical data stays interpretable as the shape evolves.

The intelligence layer *observes* — it holds no control surface. Records
are built from public seams only: event payloads, step outputs, ledger
aggregates, and the plugin health snapshot.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

RECORD_VERSION = "1.0"


class BudgetKind(StrEnum):
    TOKEN = "token"            # tokens spent vs the step's token budget
    CONTEXT = "context"        # context consumed vs the context budget
    REASONING = "reasoning"    # cognition calls vs the tier allowance
    MEMORY = "memory"          # memory records read/written per unit
    LATENCY = "latency"        # wall time vs the step timeout
    EXECUTION = "execution"    # attempts vs max retries


@dataclass(frozen=True, slots=True)
class BudgetReading:
    kind: BudgetKind
    used: float
    limit: float

    @property
    def utilization(self) -> float:
        return self.used / self.limit if self.limit else 0.0

    @property
    def exceeded(self) -> bool:
        return self.used > self.limit


@dataclass(frozen=True, slots=True)
class StepObservation:
    """Everything measurable about one executed step."""

    directive_id: str
    step_id: str
    specialist_id: str
    task_class: str
    model_id: str
    succeeded: bool
    attempts: int
    duration_ms: float
    tokens_spent: int
    cognition_calls: int
    capability_calls: int
    skills_consumed: tuple[str, ...]
    gate: str
    gate_passed: bool | None
    failure_reason: str
    budgets: tuple[BudgetReading, ...] = ()
    record_version: str = RECORD_VERSION
    observed_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True, slots=True)
class DirectiveObservation:
    """Everything measurable about one concluded directive."""

    directive_id: str
    project: str
    outcome: str                      # completed/failed/cancelled/needs_clarification
    steps: int
    duration_ms: float
    tokens_spent: int
    escalations: int
    clarifications: int               # 1 when the outcome was needs_clarification
    verification_failures: int
    record_version: str = RECORD_VERSION
    observed_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class ObservationStore:
    """In-process observation log; snapshots are JSON-safe and versioned."""

    def __init__(self) -> None:
        self.steps: list[StepObservation] = []
        self.directives: list[DirectiveObservation] = []

    def add_step(self, observation: StepObservation) -> None:
        self.steps.append(observation)

    def add_directive(self, observation: DirectiveObservation) -> None:
        self.directives.append(observation)

    def snapshot(self) -> dict[str, object]:
        return {
            "record_version": RECORD_VERSION,
            "steps": len(self.steps),
            "directives": len(self.directives),
            "generated_at": datetime.now(UTC).isoformat(),
        }
