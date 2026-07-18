"""Voice interaction for Prime — an honest, pluggable pipeline.

This module provides the *architecture* for voice interaction, not a bundled
speech engine. Wake-word detection, speech-to-text, and text-to-speech are
defined as :class:`Protocol` seams; you plug in a real engine (Vosk, Whisper,
Piper, the OS speech APIs, a cloud STT/TTS, …) to get audio. Jeevs ships:

- the pipeline orchestration (wake → capture → transcribe → Prime → speak →
  interrupt), which is real and tested with stub engines;
- a **text fallback** (`TextSpeechToText` / `RecordingTextToSpeech` /
  `PhraseWakeDetector`) that makes the whole flow runnable and testable with
  no audio hardware — this is the push-to-talk / typed path;
- honest `Unconfigured*` engines that make the *absence* of a real audio
  engine explicit rather than pretending to hear or speak.

No STT/TTS/wake model is fabricated. Wake phrase defaults to "Hey Prime".
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from jeevs.interface.personality import WAKE_PHRASE


class VoiceError(RuntimeError):
    """Raised when a required voice engine is not configured."""


@runtime_checkable
class WakeWordDetector(Protocol):
    def detect(self, chunk: str) -> bool:
        """True if the wake phrase is present in an input chunk."""


@runtime_checkable
class SpeechToText(Protocol):
    def transcribe(self, audio: object) -> str:
        """Turn captured audio into text."""


@runtime_checkable
class TextToSpeech(Protocol):
    def speak(self, text: str) -> None:
        """Render text as speech."""


@runtime_checkable
class StreamingTextToSpeech(Protocol):
    def speak(self, text: str) -> None:
        """Render text as speech."""

    def speak_chunk(self, chunk: str) -> None:
        """Render one chunk of a streamed reply (for interruptible output)."""


@runtime_checkable
class VoiceActivityDetector(Protocol):
    def is_speech(self, chunk: object) -> bool:
        """True while the input contains speech (for endpointing)."""


@dataclass(frozen=True, slots=True)
class VoiceSettings:
    wake_phrase: str = WAKE_PHRASE
    microphone: str = "default"
    push_to_talk: bool = False        # if True, skip wake detection
    vad_enabled: bool = True
    speaking_rate: float = 1.0


# -- text fallback engines (no audio hardware needed) ------------------------

class PhraseWakeDetector:
    """Detects the wake phrase as a case-insensitive substring of text."""

    def __init__(self, phrase: str = WAKE_PHRASE) -> None:
        self._phrase = phrase.lower()

    def detect(self, chunk: str) -> bool:
        return self._phrase in (chunk or "").lower()


class TextSpeechToText:
    """A 'transcriber' whose audio *is* text — the typed / push-to-talk path."""

    def transcribe(self, audio: object) -> str:
        return str(audio)


class RecordingTextToSpeech:
    """Records what would be spoken; lets tests and the terminal show output."""

    def __init__(self) -> None:
        self.spoken: list[str] = []

    def speak(self, text: str) -> None:
        self.spoken.append(text)


# -- honest 'no engine' engines ----------------------------------------------

class UnconfiguredSpeechToText:
    """Raises: there is no real STT engine wired up."""

    def transcribe(self, audio: object) -> str:
        raise VoiceError(
            "no speech-to-text engine configured — plug in Whisper/Vosk/OS STT")


class UnconfiguredTextToSpeech:
    """Reports honestly that nothing was spoken (no TTS engine)."""

    def __init__(self) -> None:
        self.spoken: list[str] = []

    def speak(self, text: str) -> None:
        # Recorded, but explicitly not rendered to audio.
        self.spoken.append(text)


@dataclass(frozen=True, slots=True)
class VoiceExchange:
    heard: str
    reply: str
    interrupted: bool = False

    def as_dict(self) -> dict[str, str | bool]:
        return {"heard": self.heard, "reply": self.reply,
                "interrupted": self.interrupted}


class VoicePipeline:
    """Wires the seams into one exchange loop.

    ``respond`` is the caller's bridge to Prime: given the transcribed text it
    returns Prime's reply (typically ``PrimeSession.say`` + a status summary).
    The pipeline handles wake gating, transcription, speaking the reply, and a
    voice interrupt hook — all real logic, testable with the text engines."""

    def __init__(self, respond: Callable[[str], str], *,
                 stt: SpeechToText | None = None,
                 tts: TextToSpeech | None = None,
                 wake: WakeWordDetector | None = None,
                 settings: VoiceSettings | None = None) -> None:
        self._respond = respond
        self._settings = settings or VoiceSettings()
        self._stt = stt or TextSpeechToText()
        self._tts = tts or RecordingTextToSpeech()
        self._wake = wake or PhraseWakeDetector(self._settings.wake_phrase)
        self._interrupt = False

    @property
    def settings(self) -> VoiceSettings:
        return self._settings

    def request_interrupt(self) -> None:
        """Signal a barge-in; the next/ongoing exchange stops speaking."""
        self._interrupt = True

    def heard_wake(self, chunk: str) -> bool:
        if self._settings.push_to_talk:
            return True                    # push-to-talk bypasses wake detection
        return self._wake.detect(chunk)

    def exchange(self, audio: object) -> VoiceExchange:
        """Run one turn: transcribe → Prime → speak. Honours push-to-talk and
        the wake phrase; a pending interrupt suppresses speaking."""
        heard = self._stt.transcribe(audio)
        if not self._settings.push_to_talk and not self._wake.detect(heard):
            return VoiceExchange(heard=heard, reply="", interrupted=False)
        # Strip the wake phrase from the command, if present.
        command = heard
        low = heard.lower()
        wp = self._settings.wake_phrase.lower()
        if wp in low:
            idx = low.index(wp) + len(wp)
            command = heard[idx:].lstrip(" ,.:")
        reply = self._respond(command)
        if self._interrupt:
            self._interrupt = False
            return VoiceExchange(heard=command, reply=reply, interrupted=True)
        self._tts.speak(reply)
        return VoiceExchange(heard=command, reply=reply, interrupted=False)

    def speak_streaming(self, text: str, *, chunk_words: int = 6) -> bool:
        """Speak a reply in chunks, stopping immediately on a barge-in.

        Returns True if it was interrupted before finishing. Real interrupt
        semantics: between chunks the pending-interrupt flag is checked, so a
        voice/keyboard barge-in stops speech mid-reply. Works with any TTS
        (chunk-aware engines get ``speak_chunk``; others get ``speak``)."""
        words = text.split()
        speak_chunk = getattr(self._tts, "speak_chunk", None)
        for i in range(0, len(words), max(1, chunk_words)):
            if self._interrupt:
                self._interrupt = False
                return True
            piece = " ".join(words[i:i + chunk_words])
            if callable(speak_chunk):
                speak_chunk(piece)
            else:
                self._tts.speak(piece)
        return False

    def spoken(self) -> list[str]:
        """What the TTS engine was asked to say (for text engines / tests)."""
        engine = self._tts
        chunks = getattr(engine, "chunks", None)
        if chunks is not None:
            return list(chunks)
        return list(getattr(engine, "spoken", []))
