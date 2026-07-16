"""Prime's directive lifecycle — the state machine every objective follows.

A *directive* is one objective under Prime's management, from intake to the
final engineering report. The phase graph is closed and enforced: an invalid
transition raises instead of corrupting the record, and every transition is
appended to an immutable history, so a directive can always explain how it
got where it is.

Reporting is unconditional by construction: every non-cancelled path runs
through ``REPORTING`` before reaching a terminal phase — Prime never goes
silent on a failure.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # imported for annotations only; no runtime cycle
    from jeevs.prime.decision import PrimeDecision
    from jeevs.prime.intent import IntentAssessment, Objective
    from jeevs.prime.planning import ExecutionPlan
    from jeevs.prime.reporting import EngineeringReport


class DirectivePhase(StrEnum):
    RECEIVED = "received"
    ASSESSING = "assessing"                  # understanding intent
    NEEDS_CLARIFICATION = "needs_clarification"
    PLANNING = "planning"
    AWAITING_APPROVAL = "awaiting_approval"  # plan-level operator approval
    EXECUTING = "executing"
    ESCALATED = "escalated"                  # paused on a governance escalation
    VERIFYING = "verifying"                  # success criteria vs evidence
    REPORTING = "reporting"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


TERMINAL_PHASES = frozenset(
    {DirectivePhase.COMPLETED, DirectivePhase.FAILED, DirectivePhase.CANCELLED}
)

# The closed transition graph. REPORTING is reachable from every working
# phase (failures report too). CANCELLED is reachable from every phase
# where work can still be abandoned; once VERIFYING begins, the work is
# done and verification + reporting always run to completion.
_CANCELLABLE = (
    DirectivePhase.ASSESSING,
    DirectivePhase.NEEDS_CLARIFICATION,
    DirectivePhase.PLANNING,
    DirectivePhase.AWAITING_APPROVAL,
    DirectivePhase.EXECUTING,
    DirectivePhase.ESCALATED,
)

TRANSITIONS: dict[DirectivePhase, frozenset[DirectivePhase]] = {
    DirectivePhase.RECEIVED: frozenset({DirectivePhase.ASSESSING, DirectivePhase.CANCELLED}),
    DirectivePhase.ASSESSING: frozenset(
        {
            DirectivePhase.NEEDS_CLARIFICATION,
            DirectivePhase.PLANNING,
            DirectivePhase.REPORTING,
            DirectivePhase.CANCELLED,
        }
    ),
    DirectivePhase.NEEDS_CLARIFICATION: frozenset(
        {DirectivePhase.REPORTING, DirectivePhase.CANCELLED}
    ),
    DirectivePhase.PLANNING: frozenset(
        {
            DirectivePhase.AWAITING_APPROVAL,
            DirectivePhase.EXECUTING,
            DirectivePhase.REPORTING,
            DirectivePhase.CANCELLED,
        }
    ),
    DirectivePhase.AWAITING_APPROVAL: frozenset(
        {DirectivePhase.EXECUTING, DirectivePhase.REPORTING, DirectivePhase.CANCELLED}
    ),
    DirectivePhase.EXECUTING: frozenset(
        {
            DirectivePhase.ESCALATED,
            DirectivePhase.VERIFYING,
            DirectivePhase.REPORTING,
            DirectivePhase.CANCELLED,
        }
    ),
    DirectivePhase.ESCALATED: frozenset(
        {DirectivePhase.EXECUTING, DirectivePhase.REPORTING, DirectivePhase.CANCELLED}
    ),
    DirectivePhase.VERIFYING: frozenset({DirectivePhase.REPORTING}),
    DirectivePhase.REPORTING: frozenset(
        # Every conclusion is reachable from REPORTING: cancelled and
        # needs-clarification directives report too, then close as CANCELLED.
        {DirectivePhase.COMPLETED, DirectivePhase.FAILED, DirectivePhase.CANCELLED}
    ),
    DirectivePhase.COMPLETED: frozenset(),
    DirectivePhase.FAILED: frozenset(),
    DirectivePhase.CANCELLED: frozenset(),
}
assert all(phase in TRANSITIONS for phase in DirectivePhase)
assert all(DirectivePhase.CANCELLED in TRANSITIONS[p] for p in _CANCELLABLE)


class InvalidTransitionError(RuntimeError):
    """A phase change the transition graph does not permit."""


@dataclass(frozen=True, slots=True)
class PhaseChange:
    phase: DirectivePhase
    at: datetime
    note: str = ""


@dataclass(slots=True)
class Directive:
    """One objective under Prime's management, with its full paper trail."""

    objective: Objective
    directive_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    phase: DirectivePhase = DirectivePhase.RECEIVED
    history: list[PhaseChange] = field(default_factory=list)
    assessment: IntentAssessment | None = None
    plan: ExecutionPlan | None = None
    run_id: str | None = None
    decisions: list[PrimeDecision] = field(default_factory=list)
    escalation_ids: list[str] = field(default_factory=list)
    failure_reason: str = ""
    report: EngineeringReport | None = None

    def __post_init__(self) -> None:
        if not self.history:
            self.history.append(
                PhaseChange(DirectivePhase.RECEIVED, datetime.now(UTC), "objective received")
            )

    def advance(self, to: DirectivePhase, note: str = "") -> None:
        """Move to ``to``, or raise :class:`InvalidTransitionError`."""
        if to not in TRANSITIONS[self.phase]:
            raise InvalidTransitionError(
                f"directive {self.directive_id}: {self.phase.value} -> {to.value} "
                "is not a permitted transition"
            )
        self.phase = to
        self.history.append(PhaseChange(to, datetime.now(UTC), note))

    @property
    def is_terminal(self) -> bool:
        return self.phase in TERMINAL_PHASES
