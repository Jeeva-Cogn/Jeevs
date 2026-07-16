"""Directive state machine: valid paths, invalid transitions, history."""

import pytest

from jeevs.prime import Directive, DirectivePhase, InvalidTransitionError, Objective
from jeevs.prime.state import TRANSITIONS


def make_directive() -> Directive:
    return Directive(objective=Objective(statement="test"))


def test_happy_path_transitions() -> None:
    directive = make_directive()
    for phase in (
        DirectivePhase.ASSESSING,
        DirectivePhase.PLANNING,
        DirectivePhase.EXECUTING,
        DirectivePhase.VERIFYING,
        DirectivePhase.REPORTING,
        DirectivePhase.COMPLETED,
    ):
        directive.advance(phase)
    assert directive.is_terminal
    # RECEIVED plus six transitions recorded.
    assert [change.phase for change in directive.history][0] is DirectivePhase.RECEIVED
    assert len(directive.history) == 7


def test_escalation_pause_and_resume() -> None:
    directive = make_directive()
    directive.advance(DirectivePhase.ASSESSING)
    directive.advance(DirectivePhase.PLANNING)
    directive.advance(DirectivePhase.EXECUTING)
    directive.advance(DirectivePhase.ESCALATED, "governance")
    directive.advance(DirectivePhase.EXECUTING, "approved")
    assert directive.phase is DirectivePhase.EXECUTING


def test_invalid_transition_raises_and_preserves_state() -> None:
    directive = make_directive()
    with pytest.raises(InvalidTransitionError):
        directive.advance(DirectivePhase.EXECUTING)  # skipping assessment/planning
    assert directive.phase is DirectivePhase.RECEIVED
    assert len(directive.history) == 1


def test_terminal_phases_have_no_exits() -> None:
    for phase in (DirectivePhase.COMPLETED, DirectivePhase.FAILED, DirectivePhase.CANCELLED):
        assert TRANSITIONS[phase] == frozenset()


def test_every_working_phase_reaches_reporting() -> None:
    # Prime never goes silent: from any phase where work can conclude,
    # REPORTING is reachable in the graph.
    for phase in (
        DirectivePhase.ASSESSING,
        DirectivePhase.NEEDS_CLARIFICATION,
        DirectivePhase.PLANNING,
        DirectivePhase.AWAITING_APPROVAL,
        DirectivePhase.EXECUTING,
        DirectivePhase.ESCALATED,
        DirectivePhase.VERIFYING,
    ):
        assert DirectivePhase.REPORTING in TRANSITIONS[phase]
