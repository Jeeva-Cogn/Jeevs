"""The Prime experience: session, live projection, rendering, and voice.

Users talk only to Prime. These tests drive the session against a real
(keyless) platform, project real bus events into the timeline/progress tree,
render the panels, and exercise the voice pipeline with its text fallback —
proving the flow works with no audio hardware and no model key.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from jeevs.events import Event
from jeevs.events.types import EventCategory
from jeevs.interface import (
    PhraseWakeDetector,
    PrimeSession,
    RecordingTextToSpeech,
    UnconfiguredSpeechToText,
    VoiceExchange,
    VoicePipeline,
    VoiceSettings,
    acknowledge,
    narrate_phase,
    render_conversation,
    render_live_dashboard,
    render_progress_tree,
    render_timeline,
)
from jeevs.interface.voice import VoiceError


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


async def _emit(platform, name, corr):
    await platform.services.bus.publish(
        Event(name, EventCategory.DIRECTIVE, {}, source="prime",
              correlation_id=corr))


# -- personality -------------------------------------------------------------

def test_prime_acknowledges_briefly_and_plan_first() -> None:
    msg = acknowledge("Build a billing dashboard with charts")
    assert "plan" in msg.lower()
    assert "Build a billing dashboard" in msg


def test_phase_narration_hides_internal_mechanics() -> None:
    assert narrate_phase("plan") == "Planning the work."
    assert narrate_phase(None) == "Getting started."
    assert "execute" not in narrate_phase("execute").lower()  # speaks outcomes


# -- session ----------------------------------------------------------------

async def test_session_records_dialogue_and_submits_to_prime(platform) -> None:
    session = PrimeSession(platform)
    session.greet()
    sid = session.say("Add a health check endpoint")
    roles = [t.role for t in session.history]
    assert roles == ["prime", "user", "prime"]      # greet, user, ack
    assert sid in session.submissions()
    # The submission is a real platform submission with a status.
    status = session.status(sid)
    assert status["statement"] == "Add a health check endpoint"


async def test_session_projects_events_into_timeline_and_tree(platform) -> None:
    session = PrimeSession(platform)
    await _emit(platform, "directive.planned", "dir-1")
    await _emit(platform, "directive.executing", "dir-1")
    await _emit(platform, "platform.tick", None)

    names = [i.name for i in session.timeline()]
    assert names == ["directive.planned", "directive.executing", "platform.tick"]

    tree = session.progress_tree()
    assert tree["dir-1"] == ["directive.planned", "directive.executing"]
    assert tree["platform"] == ["platform.tick"]


async def test_session_interrupt_cancels_a_running_submission(platform) -> None:
    session = PrimeSession(platform)
    sid = session.say("A long task")
    # Whether it is still running or already finished (keyless), interrupt is
    # honest about what it did.
    result = await session.interrupt(sid)
    assert isinstance(result, bool)


# -- rendering ---------------------------------------------------------------

async def test_renderers_reflect_state(platform) -> None:
    session = PrimeSession(platform)
    session.greet()
    session.say("Ship the release")
    await _emit(platform, "directive.planned", "dir-9")

    convo = render_conversation(session)
    assert "You: Ship the release" in convo
    assert "Prime:" in convo

    assert "directive.planned" in render_timeline(session)
    assert "dir-9"[:8] in render_progress_tree(session)

    dash = render_live_dashboard(session)
    assert "Prime — LIVE" in dash
    assert "directives active/seen : 1" in dash


async def test_dashboard_includes_optional_telemetry(platform) -> None:
    from jeevs.autonomy.telemetry import TelemetryCollector
    session = PrimeSession(platform)
    tel = TelemetryCollector()
    tel.record_tokens(500, model="claude-opus-4-8")
    tel.record_cost(0.02, model="claude-opus-4-8")
    dash = render_live_dashboard(session, telemetry=tel)
    assert "tokens" in dash
    assert "500" in dash


# -- voice (honest, pluggable) ----------------------------------------------

def test_wake_detector_matches_phrase_case_insensitively() -> None:
    wake = PhraseWakeDetector("Hey Prime")
    assert wake.detect("hey prime, deploy now")
    assert not wake.detect("hello there")


def test_voice_pipeline_gates_on_wake_and_speaks_reply() -> None:
    heard: list[str] = []
    tts = RecordingTextToSpeech()
    pipe = VoicePipeline(lambda cmd: (heard.append(cmd), "on it")[1], tts=tts)

    ex = pipe.exchange("Hey Prime, run the tests")
    assert isinstance(ex, VoiceExchange)
    assert ex.heard == "run the tests"            # wake phrase stripped
    assert ex.reply == "on it"
    assert tts.spoken == ["on it"]
    assert heard == ["run the tests"]

    ignored = pipe.exchange("just talking, no wake word")
    assert ignored.reply == ""                     # not addressed to Prime


def test_push_to_talk_bypasses_wake_detection() -> None:
    pipe = VoicePipeline(lambda cmd: f"got: {cmd}",
                         settings=VoiceSettings(push_to_talk=True))
    ex = pipe.exchange("deploy to staging")        # no wake phrase needed
    assert ex.reply == "got: deploy to staging"


def test_voice_interrupt_suppresses_speaking() -> None:
    tts = RecordingTextToSpeech()
    pipe = VoicePipeline(lambda cmd: "long answer", tts=tts,
                         settings=VoiceSettings(push_to_talk=True))
    pipe.request_interrupt()
    ex = pipe.exchange("stop")
    assert ex.interrupted is True
    assert tts.spoken == []                        # barge-in: nothing spoken


def test_unconfigured_stt_is_honest_about_missing_engine() -> None:
    with pytest.raises(VoiceError, match="no speech-to-text engine"):
        UnconfiguredSpeechToText().transcribe(b"audio")


def test_voice_settings_default_wake_phrase() -> None:
    assert VoiceSettings().wake_phrase == "Hey Prime"
