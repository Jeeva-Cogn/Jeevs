"""Real voice-engine adapters: honest availability, working fallback, barge-in.

Because no audio engine is installed in CI, these tests verify exactly the
honest behaviour the phase requires: the availability probe tells the truth,
real-engine adapters raise actionable errors when their library is missing
(never fake audio), the pure-Python VAD really discriminates energy, and the
push-to-talk / streaming text path works end to end with barge-in.
"""

from __future__ import annotations

import struct

import pytest

from jeevs.interface import (
    Pyttsx3TextToSpeech,
    RmsVoiceActivityDetector,
    StreamingRecordingTextToSpeech,
    VoiceConfig,
    VoiceError,
    VoiceSettings,
    VoskSpeechToText,
    WhisperSpeechToText,
    available_engines,
    build_pipeline,
    list_audio_devices,
)
from jeevs.interface.voice_engines import build_stt, build_tts

# -- honest availability -----------------------------------------------------

def test_available_engines_reports_every_known_engine() -> None:
    engines = {e.name: e for e in available_engines()}
    for name in ("vosk", "whisper", "pyttsx3", "webrtcvad", "sounddevice"):
        assert name in engines
        assert engines[name].install_hint.startswith("pip install")
        assert isinstance(engines[name].installed, bool)


def test_list_audio_devices_is_honest_without_a_backend() -> None:
    devices = list_audio_devices()
    # No audio backend is installed in CI; the report says so rather than
    # inventing microphones.
    if devices["backend"] is None:
        assert "no audio backend" in devices["detail"]
        assert devices["input"] == []
    else:
        assert isinstance(devices["input"], list)


# -- real adapters are honest when their engine is missing -------------------

@pytest.mark.parametrize("factory,needle", [
    (lambda: VoskSpeechToText("model"), "Vosk is not installed"),
    (lambda: WhisperSpeechToText(), "Whisper is not installed"),
    (lambda: Pyttsx3TextToSpeech(), "pyttsx3 is not installed"),
])
def test_missing_engine_raises_actionable_error(factory, needle) -> None:
    with pytest.raises(VoiceError) as info:
        factory()
    assert needle in str(info.value)
    assert "pip install" in str(info.value)


# -- pure-Python VAD (real, dependency-free) --------------------------------

def test_rms_vad_discriminates_energy() -> None:
    vad = RmsVoiceActivityDetector(threshold=1000.0)
    loud = struct.pack("<8h", *([8000] * 8))
    quiet = struct.pack("<8h", *([5] * 8))
    assert vad.is_speech(loud) is True
    assert vad.is_speech(quiet) is False
    assert vad.is_speech("not pcm") is False       # honest on bad input
    assert RmsVoiceActivityDetector.rms(b"") == 0.0


# -- streaming TTS + barge-in ------------------------------------------------

def test_streaming_speech_emits_chunks() -> None:
    cfg = VoiceConfig(tts="streaming", settings=VoiceSettings(push_to_talk=True))
    pipe = build_pipeline(lambda c: "ignored", cfg)
    interrupted = pipe.speak_streaming("one two three four five", chunk_words=2)
    assert interrupted is False
    assert pipe.spoken() == ["one two", "three four", "five"]


def test_barge_in_stops_speech_mid_reply() -> None:
    cfg = VoiceConfig(tts="streaming", settings=VoiceSettings(push_to_talk=True))
    pipe = build_pipeline(lambda c: "ignored", cfg)
    pipe.request_interrupt()
    interrupted = pipe.speak_streaming("a b c d e f", chunk_words=2)
    assert interrupted is True
    assert pipe.spoken() == []                      # nothing spoken after barge-in


def test_streaming_recorder_supports_chunks_and_full() -> None:
    tts = StreamingRecordingTextToSpeech()
    tts.speak("hello")
    tts.speak_chunk("world")
    assert tts.spoken == ["hello"]
    assert tts.chunks == ["hello", "world"]


# -- one-place config --------------------------------------------------------

def test_default_config_uses_working_text_path() -> None:
    cfg = VoiceConfig()
    assert cfg.stt == "text"
    stt = build_stt(cfg)
    assert stt.transcribe("hello prime") == "hello prime"   # typed path works
    tts = build_tts(cfg)
    assert hasattr(tts, "speak")


def test_config_requesting_missing_engine_fails_loudly() -> None:
    # Asking for Whisper must not silently downgrade — it must say Whisper is
    # missing, so the operator knows their choice did not take effect.
    with pytest.raises(VoiceError):
        build_pipeline(lambda c: "x", VoiceConfig(stt="whisper"))


def test_engine_report_is_honest() -> None:
    cfg = VoiceConfig(settings=VoiceSettings(wake_phrase="Hey Prime"))
    report = cfg.engine_report()
    assert report["wake_phrase"] == "Hey Prime"
    assert report["stt"] == "text"
    assert any(e["name"] == "whisper" for e in report["engines"])


def test_push_to_talk_pipeline_works_end_to_end() -> None:
    heard: list[str] = []
    cfg = VoiceConfig(settings=VoiceSettings(push_to_talk=True))
    pipe = build_pipeline(lambda c: (heard.append(c), f"done: {c}")[1], cfg)
    ex = pipe.exchange("deploy the release")        # no wake phrase needed
    assert ex.reply == "done: deploy the release"
    assert heard == ["deploy the release"]
