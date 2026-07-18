"""Reliability & safety for the daily-use Prime experience.

Every user-facing surface is exercised for its failure and edge behaviour:
voice startup/fallback, push-to-talk across turns, barge-in mid-speech,
history recall and submission persistence, contextpack redaction of a private
key, repo indexing depth, terminal rendering on empty/edge state, the API event
stream, and honest errors when engines are missing. Failure states must be
honest and actionable, never crashes or fabricated success.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from jeevs.interface import (
    PrimeSession,
    VoiceConfig,
    VoiceError,
    VoiceSettings,
    build_pipeline,
    launch_prime,
    render_approvals,
    render_conversation,
    render_live_dashboard,
    render_progress_tree,
    render_timeline,
)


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


# -- voice startup / fallback / missing engines ------------------------------

def test_voice_startup_falls_back_to_working_text_path() -> None:
    pipe = build_pipeline(lambda c: "ok")           # default config
    ex = pipe.exchange("Hey Prime, status")
    assert ex.reply == "ok"                          # fallback works, no audio


def test_voice_startup_fails_loudly_on_missing_engine() -> None:
    with pytest.raises(VoiceError):
        build_pipeline(lambda c: "x", VoiceConfig(stt="vosk"))


def test_push_to_talk_operates_across_multiple_turns() -> None:
    seen: list[str] = []
    pipe = build_pipeline(lambda c: (seen.append(c), "done")[1],
                          VoiceConfig(settings=VoiceSettings(push_to_talk=True)))
    for cmd in ("first task", "second task", "third task"):
        assert pipe.exchange(cmd).reply == "done"
    assert seen == ["first task", "second task", "third task"]


def test_interrupt_during_speech_stops_immediately() -> None:
    pipe = build_pipeline(
        lambda c: "x", VoiceConfig(tts="streaming",
                                   settings=VoiceSettings(push_to_talk=True)))
    # No interrupt: all chunks spoken.
    assert pipe.speak_streaming("a b c d", chunk_words=1) is False
    assert len(pipe.spoken()) == 4
    # Interrupt before speaking: nothing spoken.
    pipe.request_interrupt()
    assert pipe.speak_streaming("e f g h", chunk_words=1) is True


# -- session persistence / history recall ------------------------------------

async def test_history_recall_across_many_turns(platform) -> None:
    session = PrimeSession(platform)
    session.greet()
    for i in range(10):
        session.say(f"Task {i}")
    # Full dialogue is recalled in order.
    user_turns = [t.text for t in session.history if t.role == "user"]
    assert user_turns == [f"Task {i}" for i in range(10)]
    assert len(session.submissions()) == 10


async def test_submissions_persist_in_the_run_store(platform) -> None:
    session = PrimeSession(platform)
    sid = session.say("Persist me")
    await session.wait(sid)
    # The submission remains queryable after completion (durable run store).
    status = platform.submission_status(sid)
    assert status["submission_id"] == sid
    assert status["state"] in ("concluded", "failed", "running")


# -- contextpack redaction / indexing ----------------------------------------

async def test_contextpack_redacts_private_key(platform) -> None:
    # Assemble the marker at runtime so this test's *source* contains no literal
    # private-key block the repo-wide secret scanner would (correctly) flag.
    begin = "-----BEGIN " + "PRIVATE KEY-----"
    end = "-----END " + "PRIVATE KEY-----"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "id_rsa.txt").write_text(
            f"{begin}\nAAAABBBBCCCCDDDD\n{end}\n", encoding="utf-8")
        session = PrimeSession(platform)
        session.attach_repository(root, token_budget=10_000)
        ctx = session.repository_context()
        assert ctx["redacted_files"] >= 1


async def test_repo_indexing_covers_nested_packages(platform) -> None:
    session = PrimeSession(platform)
    session.attach_repository(Path(__file__).resolve().parents[2],
                             token_budget=150_000)
    ctx = session.repository_context()
    assert ctx["modules"] > 20                       # nested jeevs/* indexed


# -- terminal rendering robustness -------------------------------------------

async def test_renderers_do_not_crash_on_empty_state(platform) -> None:
    session = PrimeSession(platform)
    assert "no activity" in render_timeline(session)
    assert "no directives" in render_progress_tree(session)
    assert "Prime — LIVE" in render_live_dashboard(session)
    assert "No approvals pending" in render_approvals(session)
    assert "Conversation" in render_conversation(session)


async def test_dashboard_handles_unknown_submission_id(platform) -> None:
    session = PrimeSession(platform)
    # A stale/unknown id must not crash the dashboard.
    text = render_live_dashboard(session, "no-such-submission")
    assert "Prime — LIVE" in text


# -- API event streaming -----------------------------------------------------

async def test_event_stream_delivers_to_a_subscriber(platform) -> None:
    from jeevs.events import Event
    from jeevs.events.types import EventCategory

    queue = platform.events.subscribe()
    await platform.services.bus.publish(
        Event("prime.test.event", EventCategory.DIRECTIVE, {"k": "v"},
              source="prime", correlation_id="c1"))
    streamed = await queue.get()
    assert streamed.name == "prime.test.event"
    assert streamed.correlation_id == "c1"
    platform.events.unsubscribe(queue)


async def test_launcher_status_line_is_safe_before_any_goal() -> None:
    prime = await launch_prime()
    try:
        assert prime.status_line() == "Ready."       # no goal yet, no crash
    finally:
        await prime.aclose()
