"""Live execution narration — what the user sees while Prime works.

The :class:`ProgressReporter` turns the delivery lifecycle into the short
status lines a user actually reads::

    Planning...
    Architecture...
    Backend...
    Frontend...
    Testing...
    Security...
    Documentation...
    Deployment...
    Completed.

Two inputs feed it: the director announces phase transitions directly, and
Prime's event bus supplies step-level activity during implementation
(``workflow.step.started`` events are translated to lane labels through the
step-id → label map the director registers). Every line is also appended to
the workspace timeline, so the live view and the durable record agree.

The reporter never invents progress: it only narrates transitions and
events that actually happened.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum

from jeevs.events import CoreEvents, Event, EventBus


class DeliveryPhase(StrEnum):
    """The delivery lifecycle. Terminal phases: COMPLETED, FAILED,
    NEEDS_CLARIFICATION."""

    INTAKE = "intake"
    REQUIREMENTS = "requirements"
    ARCHITECTURE = "architecture"
    ARCHITECTURE_REVIEW = "architecture_review"
    PLANNING = "planning"
    IMPLEMENTATION = "implementation"
    SELF_REVIEW = "self_review"
    FIXING = "fixing"
    DOCUMENTATION = "documentation"
    PACKAGING = "packaging"
    COMPLETED = "completed"
    FAILED = "failed"
    NEEDS_CLARIFICATION = "needs_clarification"


TERMINAL_DELIVERY_PHASES = frozenset({
    DeliveryPhase.COMPLETED,
    DeliveryPhase.FAILED,
    DeliveryPhase.NEEDS_CLARIFICATION,
})

_PHASE_LABELS: dict[DeliveryPhase, str] = {
    DeliveryPhase.INTAKE: "Understanding the request...",
    DeliveryPhase.REQUIREMENTS: "Planning...",
    DeliveryPhase.ARCHITECTURE: "Architecture...",
    DeliveryPhase.ARCHITECTURE_REVIEW: "Reviewing the architecture...",
    DeliveryPhase.PLANNING: "Building the implementation plan...",
    DeliveryPhase.IMPLEMENTATION: "Implementing...",
    DeliveryPhase.SELF_REVIEW: "Reviewing...",
    DeliveryPhase.FIXING: "Fixing...",
    DeliveryPhase.DOCUMENTATION: "Documentation...",
    DeliveryPhase.PACKAGING: "Deployment...",
    DeliveryPhase.COMPLETED: "Completed.",
    DeliveryPhase.FAILED: "Failed.",
    DeliveryPhase.NEEDS_CLARIFICATION: "Questions for you.",
}


class ProgressReporter:
    """Collects and emits the live status lines of one delivery."""

    def __init__(self, listener: Callable[[str], None] | None = None) -> None:
        self._listener = listener
        self.lines: list[str] = []
        self._step_labels: dict[str, str] = {}
        self._announced_steps: set[str] = set()
        self._detach: Callable[[], None] | None = None

    # -- direct narration ----------------------------------------------------

    def phase(self, phase: DeliveryPhase, detail: str = "") -> str:
        label = _PHASE_LABELS[phase]
        if detail:
            label = f"{label[:-3] if label.endswith('...') else label} — {detail}"
            if _PHASE_LABELS[phase].endswith("..."):
                label += "..."
        return self._emit(label)

    def note(self, line: str) -> str:
        return self._emit(line)

    def _emit(self, line: str) -> str:
        self.lines.append(line)
        if self._listener is not None:
            self._listener(line)
        return line

    # -- bus-driven narration (implementation steps) -------------------------

    def register_steps(self, labels: dict[str, str]) -> None:
        """Map step ids to display labels ("module-api" -> "Backend...")."""
        self._step_labels.update(labels)
        self._announced_steps.clear()

    def attach(self, bus: EventBus) -> None:
        """Narrate step starts from Prime's real event stream."""
        if self._detach is not None:
            return
        self._detach = bus.subscribe(CoreEvents.STEP_STARTED, self._on_step)

    def detach(self) -> None:
        if self._detach is not None:
            self._detach()
            self._detach = None

    def _on_step(self, event: Event) -> None:
        step_id = str(event.payload.get("step_id", ""))
        label = self._step_labels.get(step_id)
        if label and step_id not in self._announced_steps:
            self._announced_steps.add(step_id)
            self._emit(label)


def step_labels_for_lanes(lane_by_item: dict[str, str]) -> dict[str, str]:
    """Display labels for implementation step ids, from their lanes.

    ``lane_by_item`` maps step/work-item ids to lane names ("backend",
    "frontend", "database", "infrastructure") or assurance concerns
    ("security", "tests", "docs", "review")."""
    labels = {
        "backend": "Backend...",
        "frontend": "Frontend...",
        "database": "Database...",
        "infrastructure": "Infrastructure...",
        "security": "Security...",
        "tests": "Testing...",
        "docs": "Documentation...",
        "review": "Code review...",
    }
    return {
        item_id: labels.get(lane, f"{lane.capitalize()}...")
        for item_id, lane in lane_by_item.items()
    }
