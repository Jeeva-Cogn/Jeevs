"""Daily-use Prime flow: goals, resume, summary, contextpack, orchestration.

Drives PrimeSession against a real keyless platform to prove the everyday
conversational controls work (new goal / clear / resume / summary / streaming
narration), that a repository is packed and attached with real redaction and
budgeting, and that Prime's specialist selection is visible and explained from
the frozen organization — never exposing internals, never faking activity.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from jeevs.events import Event
from jeevs.events.types import EventCategory
from jeevs.interface import PrimeSession


@pytest.fixture
async def platform():
    with tempfile.TemporaryDirectory() as tmp:
        from jeevs.platform import JeevsPlatform
        p = JeevsPlatform(state_dir=Path(tmp))
        await p.start()
        try:
            yield p
        finally:
            await p.stop()


# -- daily-use controls ------------------------------------------------------

async def test_new_goal_clear_and_current(platform) -> None:
    session = PrimeSession(platform)
    sid = session.say("Build a login page")
    assert session.current_goal()["statement"] == "Build a login page"
    session.clear_goal()
    assert session.current_goal() is None
    sid2 = session.new_goal("Add billing")
    assert sid2 != sid
    assert session.current_goal()["statement"] == "Add billing"


async def test_resume_refocuses_and_reports_status(platform) -> None:
    session = PrimeSession(platform)
    sid = session.say("A task")
    session.clear_goal()
    status = session.resume(sid)
    assert status["submission_id"] == sid
    assert session.current_goal()["submission_id"] == sid
    with pytest.raises(ValueError):
        PrimeSession(platform).resume()          # nothing to resume


async def test_session_summary_counts_goals_and_turns(platform) -> None:
    session = PrimeSession(platform)
    session.greet()
    session.say("Goal one")
    session.say("Goal two")
    summary = session.session_summary()
    assert summary["goals"] == 2
    assert summary["turns"] >= 4                 # greet + 2*(user+ack)
    assert summary["repository_attached"] is False
    assert isinstance(summary["states"], dict)


async def test_stream_narration_yields_until_terminal(platform) -> None:
    session = PrimeSession(platform)
    sid = session.say("Something")
    await session.wait(sid)                       # let it reach a terminal state
    lines = [line async for line in session.stream_narration(sid)]
    assert lines                                  # at least one phase line
    assert all(isinstance(x, str) for x in lines)


# -- contextpack integration -------------------------------------------------

async def test_attach_repository_packs_and_summarizes(platform) -> None:
    session = PrimeSession(platform)
    repo = Path(__file__).resolve().parents[2]
    summary = session.attach_repository(repo, token_budget=60_000)
    assert summary["files"] > 20
    assert summary["tokens"] <= 60_000
    assert summary["modules"] > 0
    ctx = session.repository_context()
    assert ctx["root"].endswith("Jeevs-AI") or ctx["files"] == summary["files"]


async def test_say_with_repository_passes_context_to_prime(platform) -> None:
    session = PrimeSession(platform)
    session.attach_repository(Path(__file__).resolve().parents[2],
                             token_budget=40_000)
    sid = session.say("Improve the API", include_repository=True)
    # The objective Prime received carries a repository-context constraint.
    submission = platform.submissions[sid]
    assert any("Repository context" in c for c in submission.objective.constraints)


async def test_repository_context_is_none_before_attach(platform) -> None:
    session = PrimeSession(platform)
    assert session.repository_context() is None


# -- orchestration visibility ------------------------------------------------

async def _activate(platform, name, corr="d1"):
    await platform.services.bus.publish(Event(
        "prime.specialist.activated", EventCategory.DIRECTIVE,
        {"specialist": name}, source="prime", correlation_id=corr))


async def _deactivate(platform, name, corr="d1"):
    await platform.services.bus.publish(Event(
        "prime.specialist.deactivated", EventCategory.DIRECTIVE,
        {"specialist": name}, source="prime", correlation_id=corr))


async def test_active_specialists_tracks_activation_and_deactivation(platform) -> None:
    session = PrimeSession(platform)
    await _activate(platform, "API Contract Architect")
    await _activate(platform, "Widget Maker")
    assert session.active_specialists() == ["API Contract Architect", "Widget Maker"]
    await _deactivate(platform, "Widget Maker")
    assert session.active_specialists() == ["API Contract Architect"]


async def test_explain_selection_uses_the_org_for_real_specialists(platform) -> None:
    session = PrimeSession(platform)
    await _activate(platform, "API Contract Architect")
    explained = session.explain_selection()
    assert len(explained) == 1
    entry = explained[0]
    assert entry["specialist"] == "API Contract Architect"
    assert entry["department"] == "System Design"
    assert "contract" in entry["why"].lower()


async def test_explain_selection_is_honest_about_unknown_names(platform) -> None:
    session = PrimeSession(platform)
    await _activate(platform, "Not A Real Specialist")
    explained = session.explain_selection()
    assert explained == [{"specialist": "Not A Real Specialist", "why": "engaged"}]
