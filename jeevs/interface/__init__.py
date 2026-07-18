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
    TextToSpeech,
    UnconfiguredSpeechToText,
    UnconfiguredTextToSpeech,
    VoiceExchange,
    VoicePipeline,
    VoiceSettings,
    WakeWordDetector,
)

__all__ = [
    "GREETING",
    "PRIME_NAME",
    "PRIME_ROLE",
    "PhraseWakeDetector",
    "PrimeSession",
    "RecordingTextToSpeech",
    "SpeechToText",
    "TextToSpeech",
    "TimelineItem",
    "Turn",
    "UnconfiguredSpeechToText",
    "UnconfiguredTextToSpeech",
    "VoiceExchange",
    "VoicePipeline",
    "VoiceSettings",
    "WAKE_PHRASE",
    "WakeWordDetector",
    "acknowledge",
    "narrate_phase",
    "render_approvals",
    "render_conversation",
    "render_live_dashboard",
    "render_progress_tree",
    "render_timeline",
    "summarize_outcome",
]
