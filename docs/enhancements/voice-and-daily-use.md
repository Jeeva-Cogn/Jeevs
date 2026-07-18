# Using Prime every day — voice, terminal, and repositories

Prime is your engineering lead. You talk to Prime; Prime plans, delegates to
specialists internally, and reports back. This guide is how to run it daily.
Everything here matches the implementation — where an external engine is
required, that is stated plainly, and the fallback that works without it is
called out.

## Launch Prime

One call wires a ready-to-use Prime (session + voice, over the platform):

```python
import asyncio
from jeevs.interface import launch_prime, VoiceConfig, VoiceSettings

async def main():
    prime = await launch_prime(
        voice=VoiceConfig(settings=VoiceSettings(push_to_talk=True)))
    try:
        prime.session.say("Add a health check endpoint")
        print(prime.status_line())
    finally:
        await prime.aclose()

asyncio.run(main())
```

Or use the terminal client directly:

```bash
python -m jeevs.interface
```

Model-backed *execution* needs `ANTHROPIC_API_KEY`. Without it you can still
drive the whole interface and watch Prime plan, delegate, and build a timeline;
generation is simply reported as unavailable — never faked.

## Terminal chat

```
you> Add a billing dashboard
Prime: Understood — "Add a billing dashboard". I'll plan this, delegate
       internally, and keep you posted on progress.
```

Commands:

| Command | Does |
|---|---|
| `/timeline` | live execution timeline |
| `/progress` | progress tree (per directive) |
| `/dashboard` | Prime live dashboard (goal, phase, specialists, approvals, tokens/cost) |
| `/specialists` | who Prime engaged and **why** (from the org) |
| `/approvals`, `/approve <id>`, `/reject <id>` | approval dialogs |
| `/interrupt <submission>` | stop a running goal |
| `/new <goal>`, `/clear`, `/resume [id]` | new / clear / re-focus a goal |
| `/summary` | session recap |
| `/repo <path>` | pack a repository and attach it as context |
| `/quit` | exit |

## Voice mode — what works out of the box, what plugs in

The voice pipeline (`jeevs.interface.voice` + `voice_engines`) is real
orchestration with pluggable engines.

**Works with no audio dependency:**
- **Push-to-talk / typed** path — a fully working fallback (`VoiceSettings(push_to_talk=True)`).
- **Wake-phrase gating** — "Hey Prime" detected in text (`PhraseWakeDetector`).
- **Energy VAD** — `RmsVoiceActivityDetector` over 16-bit PCM (pure Python).
- **Barge-in** — `VoicePipeline.speak_streaming` stops mid-reply on interrupt.

**Plug in a real engine for audio** (honest — nothing is faked):

```python
from jeevs.interface import VoiceConfig, VoiceSettings, available_engines, build_pipeline

# See exactly what is installed on this machine:
for e in available_engines():
    print(e.name, "installed" if e.installed else e.install_hint)

cfg = VoiceConfig(
    stt="whisper",            # or "vosk", or "text" (typed fallback)
    tts="pyttsx3",            # or "recording"/"streaming"
    whisper_model="base",
    settings=VoiceSettings(wake_phrase="Hey Prime", microphone="default"),
)
pipeline = build_pipeline(respond, cfg)   # raises a clear error if the engine is missing
```

Supported adapters (each raises an actionable error if its library isn't
installed — never a silent downgrade):

| Role | Adapter | Install |
|---|---|---|
| STT | `VoskSpeechToText` | `pip install vosk` + a model |
| STT | `WhisperSpeechToText` | `pip install openai-whisper` |
| TTS | `Pyttsx3TextToSpeech` | `pip install pyttsx3` |
| Devices | `list_audio_devices()` | `pip install sounddevice` |

`VoiceConfig.engine_report()` prints the effective configuration and the
availability of every engine, so the missing-engine state is always explicit.

## Prime on a repository (contextpack)

When your goal is about a codebase, attach it — Prime works with a
token-budgeted bundle, not the raw tree:

```python
prime.session.attach_repository(".", token_budget=100_000)
prime.session.say("Refactor the auth module", include_repository=True)
```

`attach_repository` packs the repo with `jeevs.contextpack`: a directory tree
and a Python **code map** (imports + top-level symbols), caches/binaries/
oversized files excluded, and **secrets redacted before anything leaves the
tree**. `repository_context()` returns the summary (files, tokens, truncated,
redacted files, modules).

## Desktop and web

The terminal client is the reference view. A web chat and a desktop shell are
**thin views over the same session data and the already-shipped control
plane** (`/api/v1` REST, the SSE/WebSocket event stream, the OpenAPI schema).
They render history, timeline, progress tree, dashboard, approvals, a voice
toggle, a push-to-talk button, microphone status, and a speaking indicator —
all fed by `PrimeSession` and the API. This repository ships that session core
and the API they consume; it does not bundle a GUI binary, and does not pretend
to.

## Honest status

- **Real and working now:** terminal chat, streaming narration, timeline,
  progress tree, dashboard, approvals, interrupt, resume/summary, contextpack
  attachment, specialist visibility, push-to-talk voice, wake gating, RMS VAD,
  barge-in, the one-call launcher.
- **Pluggable (real adapters, engine not bundled):** Whisper/Vosk STT, pyttsx3
  TTS, sounddevice device selection, production wake-word engines.
- **Requires a key:** model-backed generation (`ANTHROPIC_API_KEY`).
- **Not shipped here:** a packaged desktop/web GUI binary — those are thin
  front ends over the documented API and session.
