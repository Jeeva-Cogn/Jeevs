"""Real voice-engine adapters and one-place voice configuration.

These adapters integrate *real* speech engines through the existing voice
seams. Each optional engine (Vosk, Whisper, pyttsx3, sounddevice, …) is
imported lazily; if the library is not installed the adapter raises an
actionable :class:`VoiceError` telling you exactly what to install — it never
fakes audio. What ships working with no external dependency: a pure-Python
energy VAD, a streaming recorder, the push-to-talk / typed text path, and an
honest availability probe.

Audio hardware and models are not bundled. :func:`available_engines` reports
exactly what is and is not configured on this machine, so the missing-engine
state is always explicit.
"""

from __future__ import annotations

import importlib.util
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from jeevs.interface.voice import (
    PhraseWakeDetector,
    RecordingTextToSpeech,
    TextSpeechToText,
    VoiceError,
    VoicePipeline,
    VoiceSettings,
)

# Known optional engines and the pip target that provides each.
_OPTIONAL_ENGINES: dict[str, str] = {
    "vosk": "vosk",
    "whisper": "openai-whisper",
    "faster_whisper": "faster-whisper",
    "pyttsx3": "pyttsx3",
    "webrtcvad": "webrtcvad",
    "sounddevice": "sounddevice",
    "speech_recognition": "SpeechRecognition",
    "pvporcupine": "pvporcupine",
    "openwakeword": "openwakeword",
}


def _installed(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


@dataclass(frozen=True, slots=True)
class EngineStatus:
    name: str
    installed: bool
    install_hint: str

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "installed": self.installed,
                "install_hint": self.install_hint}


def available_engines() -> list[EngineStatus]:
    """Honest availability of every known optional voice engine."""
    return [
        EngineStatus(name=name, installed=_installed(name),
                     install_hint=f"pip install {pip}")
        for name, pip in sorted(_OPTIONAL_ENGINES.items())
    ]


def list_audio_devices() -> dict[str, Any]:
    """Real audio device inventory via sounddevice, or an honest 'no backend'."""
    if not _installed("sounddevice"):
        return {"backend": None,
                "detail": "no audio backend (pip install sounddevice)",
                "input": [], "output": []}
    import sounddevice  # type: ignore[import-not-found]

    devices = sounddevice.query_devices()
    inputs = [d["name"] for d in devices if d.get("max_input_channels", 0) > 0]
    outputs = [d["name"] for d in devices if d.get("max_output_channels", 0) > 0]
    return {"backend": "sounddevice", "input": inputs, "output": outputs}


# -- pure-Python engines (no external dependency) ----------------------------

class RmsVoiceActivityDetector:
    """Energy-based VAD over 16-bit little-endian PCM. Real and dependency-free.

    ``is_speech`` returns True when the RMS amplitude of a PCM frame exceeds a
    threshold — a genuine (if simple) endpointing signal, testable with
    synthetic samples. For production-grade VAD, plug in webrtcvad through the
    same :class:`VoiceActivityDetector` protocol."""

    def __init__(self, threshold: float = 500.0) -> None:
        self._threshold = threshold

    @staticmethod
    def rms(pcm16: bytes) -> float:
        if len(pcm16) < 2:
            return 0.0
        n = len(pcm16) // 2
        total = 0
        for i in range(0, n * 2, 2):
            sample = int.from_bytes(pcm16[i:i + 2], "little", signed=True)
            total += sample * sample
        return math.sqrt(total / n)

    def is_speech(self, chunk: object) -> bool:
        if not isinstance(chunk, (bytes, bytearray)):
            return False
        return self.rms(bytes(chunk)) >= self._threshold


class StreamingRecordingTextToSpeech:
    """A streaming-capable TTS recorder: supports interruptible chunk output.

    Works with no audio hardware; the terminal shows the text, tests assert the
    chunks. Real TTS engines implement the same ``speak`` / ``speak_chunk``
    seam and render audio."""

    def __init__(self) -> None:
        self.chunks: list[str] = []
        self.spoken: list[str] = []

    def speak(self, text: str) -> None:
        self.spoken.append(text)
        self.chunks.append(text)

    def speak_chunk(self, chunk: str) -> None:
        self.chunks.append(chunk)


# -- lazy real-engine adapters (honest when missing) -------------------------

class VoskSpeechToText:
    """Offline STT via Vosk. Requires ``pip install vosk`` and a model dir."""

    def __init__(self, model_path: str) -> None:
        if not _installed("vosk"):
            raise VoiceError(
                "Vosk is not installed — `pip install vosk` and download a "
                "model from https://alphacephei.com/vosk/models")
        import json

        import vosk  # type: ignore[import-not-found]
        self._json = json
        self._model = vosk.Model(model_path)
        self._Recognizer = vosk.KaldiRecognizer

    def transcribe(self, audio: object) -> str:
        if not isinstance(audio, (bytes, bytearray)):
            raise VoiceError("Vosk expects 16-bit PCM bytes")
        recognizer = self._Recognizer(self._model, 16000)
        recognizer.AcceptWaveform(bytes(audio))
        result = self._json.loads(recognizer.FinalResult())
        return str(result.get("text", ""))


class WhisperSpeechToText:
    """STT via OpenAI Whisper. Requires ``pip install openai-whisper``."""

    def __init__(self, model: str = "base") -> None:
        if not _installed("whisper"):
            raise VoiceError(
                "Whisper is not installed — `pip install openai-whisper`")
        import whisper  # type: ignore[import-not-found]
        self._model = whisper.load_model(model)

    def transcribe(self, audio: object) -> str:
        # Whisper accepts a file path or a numpy float32 array.
        result = self._model.transcribe(audio)
        return str(result.get("text", "")).strip()


class Pyttsx3TextToSpeech:
    """Offline TTS via pyttsx3 (SAPI5/NSSpeech/espeak). ``pip install pyttsx3``."""

    def __init__(self, *, rate: float = 1.0, voice: str = "") -> None:
        if not _installed("pyttsx3"):
            raise VoiceError("pyttsx3 is not installed — `pip install pyttsx3`")
        import pyttsx3  # type: ignore[import-not-found]
        self._engine = pyttsx3.init()
        if voice:
            self._engine.setProperty("voice", voice)
        base = self._engine.getProperty("rate")
        self._engine.setProperty("rate", int(base * rate))

    def speak(self, text: str) -> None:
        self._engine.say(text)
        self._engine.runAndWait()

    def speak_chunk(self, chunk: str) -> None:
        self._engine.say(chunk)
        self._engine.runAndWait()


# -- one-place configuration -------------------------------------------------

@dataclass(frozen=True, slots=True)
class VoiceConfig:
    """All voice configuration in one place."""

    settings: VoiceSettings = field(default_factory=VoiceSettings)
    stt: str = "text"          # "text" | "vosk" | "whisper"
    tts: str = "recording"     # "recording" | "pyttsx3"
    wake: str = "phrase"       # "phrase" (substring) — real engines plug in too
    vosk_model_path: str = ""
    whisper_model: str = "base"
    output_device: str = "default"

    def engine_report(self) -> dict[str, Any]:
        """Honest report of what this config will actually use."""
        return {
            "stt": self.stt,
            "tts": self.tts,
            "wake": self.wake,
            "push_to_talk": self.settings.push_to_talk,
            "wake_phrase": self.settings.wake_phrase,
            "microphone": self.settings.microphone,
            "output_device": self.output_device,
            "engines": [s.as_dict() for s in available_engines()],
        }


def build_stt(config: VoiceConfig) -> Any:
    if config.stt == "vosk":
        return VoskSpeechToText(config.vosk_model_path)
    if config.stt == "whisper":
        return WhisperSpeechToText(config.whisper_model)
    return TextSpeechToText()          # working push-to-talk / typed fallback


def build_tts(config: VoiceConfig) -> Any:
    if config.tts == "pyttsx3":
        return Pyttsx3TextToSpeech(rate=config.settings.speaking_rate)
    if config.tts == "streaming":
        return StreamingRecordingTextToSpeech()
    return RecordingTextToSpeech()


def build_pipeline(respond: Callable[[str], str], config: VoiceConfig | None = None
                   ) -> VoicePipeline:
    """Build a VoicePipeline from a single config, falling back honestly.

    If a real STT/TTS engine is requested but not installed, its constructor
    raises a clear VoiceError — this function does not silently downgrade,
    because a caller asking for Whisper should hear that Whisper is missing,
    not get faked audio. The default config uses the working text path."""
    cfg = config or VoiceConfig()
    return VoicePipeline(
        respond,
        stt=build_stt(cfg),
        tts=build_tts(cfg),
        wake=PhraseWakeDetector(cfg.settings.wake_phrase),
        settings=cfg.settings,
    )
