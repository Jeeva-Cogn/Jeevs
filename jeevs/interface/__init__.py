"""The Prime experience — the public interface to Prime.

Users interact only with Prime, never with specialists. This package composes
the frozen platform surface into a conversational experience: a session that
records dialogue and submits work to Prime, live timeline / progress-tree /
dashboard renderers, and an honest, pluggable voice pipeline (text/push-to-talk
fallback works out of the box; real STT/TTS/wake engines plug into defined
seams — none is fabricated).

The terminal client (`python -m jeevs.interface`) is the reference view; the
web and desktop clients render the same session data over the existing API and
SSE stream. Prime's behaviour is unchanged — this layer only presents it.
"""

from jeevs.interface.companion import (
    CompanionFeed,
    FeedItem,
    PushChannel,
    RecordingPushChannel,
)
from jeevs.interface.launcher import LaunchedPrime, launch_prime
from jeevs.interface.personality import (
    GREETING,
    PRIME_NAME,
    PRIME_ROLE,
    WAKE_PHRASE,
    acknowledge,
    narrate_phase,
    summarize_outcome,
)
from jeevs.interface.render import (
    render_approvals,
    render_conversation,
    render_live_dashboard,
    render_progress_tree,
    render_timeline,
)
from jeevs.interface.session import PrimeSession, TimelineItem, Turn
from jeevs.interface.voice import (
    PhraseWakeDetector,
    RecordingTextToSpeech,
    SpeechToText,
    StreamingTextToSpeech,
    TextToSpeech,
    UnconfiguredSpeechToText,
    UnconfiguredTextToSpeech,
    VoiceError,
    VoiceExchange,
    VoicePipeline,
    VoiceSettings,
    WakeWordDetector,
)
from jeevs.interface.voice_engines import (
    EngineStatus,
    Pyttsx3TextToSpeech,
    RmsVoiceActivityDetector,
    StreamingRecordingTextToSpeech,
    VoiceConfig,
    VoskSpeechToText,
    WhisperSpeechToText,
    available_engines,
    build_pipeline,
    list_audio_devices,
)

__all__ = [
    "GREETING",
    "PRIME_NAME",
    "PRIME_ROLE",
    "CompanionFeed",
    "EngineStatus",
    "FeedItem",
    "LaunchedPrime",
    "PhraseWakeDetector",
    "PushChannel",
    "RecordingPushChannel",
    "PrimeSession",
    "Pyttsx3TextToSpeech",
    "RecordingTextToSpeech",
    "RmsVoiceActivityDetector",
    "SpeechToText",
    "StreamingRecordingTextToSpeech",
    "StreamingTextToSpeech",
    "TextToSpeech",
    "TimelineItem",
    "Turn",
    "UnconfiguredSpeechToText",
    "UnconfiguredTextToSpeech",
    "VoiceConfig",
    "VoiceError",
    "VoiceExchange",
    "VoicePipeline",
    "VoiceSettings",
    "VoskSpeechToText",
    "WAKE_PHRASE",
    "WakeWordDetector",
    "WhisperSpeechToText",
    "acknowledge",
    "available_engines",
    "build_pipeline",
    "launch_prime",
    "list_audio_devices",
    "narrate_phase",
    "render_approvals",
    "render_conversation",
    "render_live_dashboard",
    "render_progress_tree",
    "render_timeline",
    "summarize_outcome",
]
