# The Prime Experience

Users interact with **Prime** — the Executive Engineering Director — and only
Prime. Prime plans first, delegates to specialists internally, reviews
internally, and returns concise progress. The interface layer
(`jeevs.interface`) presents that work; it adds no behaviour to Prime (frozen)
and talks to no specialist directly.

## What ships and works today

| Capability | Where | Status |
|---|---|---|
| Conversational session with Prime | `PrimeSession` | **Real** — records dialogue, submits objectives to Prime via the frozen platform API |
| Streaming live timeline | `PrimeSession.timeline` | **Real** — projects the platform's `EventStreamBridge` events in order |
| Progress tree (per directive) | `PrimeSession.progress_tree` | **Real** — groups live events by directive/correlation id |
| Live dashboard (goal, phase, specialists, approvals, tokens, cost) | `render_live_dashboard` | **Real** — composes session state + Phase-5E observability |
| Approval dialogs | `pending_approvals` / `approve` / `reject` | **Real** — over Prime's escalation coordinator (requester ≠ resolver) |
| Interrupt / resume | `interrupt` | **Real** — cancels a running submission task |
| Terminal chat | `python -m jeevs.interface` | **Real** — the reference client |
| Conversation history | `PrimeSession.history` | **Real** |
| Dark mode / responsive layout | web/desktop clients | **Design** — served by the web/desktop client, not the Python core |

Model-backed *execution* needs `ANTHROPIC_API_KEY`. Without it you can still
drive the interface and watch the structure (planning, delegation, timeline);
generation is simply unavailable — reported honestly, not faked.

## Prime's personality

Prime behaves like a senior engineering lead (`jeevs.interface.personality`):
a brief, plan-first acknowledgement (`acknowledge`), outcome-first phase
narration that hides internal mechanics (`narrate_phase`), and a concise
closing summary (`summarize_outcome`). It never exposes unnecessary internal
complexity.

## Web and desktop

The web and desktop clients are **thin views over the same data** the session
exposes, delivered over the **already-shipped** control plane: REST under
`/api/v1`, the SSE/WebSocket event stream, and the OpenAPI schema
(`create_app().openapi()`). The Python core returns everything a UI needs
(history, timeline, progress tree, dashboard, approvals); a browser or Electron
shell renders it with dark mode and a responsive layout. Those GUI shells are
front-end artifacts — this repository ships the **interface core and the API
they consume**, not a bundled binary, and does not pretend to.

## Voice mode — honest, pluggable

`jeevs.interface.voice` provides the **architecture** for "Hey Prime" voice
interaction, not a bundled speech engine:

- **Seams** (`Protocol`s): `WakeWordDetector`, `SpeechToText`, `TextToSpeech`,
  `VoiceActivityDetector`. Plug in a real engine (Whisper/Vosk for STT,
  Piper/OS TTS, a wake-word model) to get audio.
- **Pipeline** (`VoicePipeline`): the real orchestration — wake gating,
  transcription, Prime bridging, speaking, and voice barge-in/interrupt. It is
  tested end to end with the text engines.
- **Text fallback** (`TextSpeechToText`, `RecordingTextToSpeech`,
  `PhraseWakeDetector`): the push-to-talk / typed path that works with **no
  audio hardware**.
- **Honest "no engine" engines** (`UnconfiguredSpeechToText`): make the absence
  of a real audio engine explicit — they raise or record rather than pretend to
  hear or speak.
- **Settings** (`VoiceSettings`): wake phrase (default **"Hey Prime"**),
  microphone selection, push-to-talk, VAD toggle, speaking rate.

No STT/TTS/wake model is fabricated. What is claimed is exactly what runs: the
pipeline logic and the text/push-to-talk path. Add an engine and the same
pipeline drives real speech.

## Try it

```bash
python -m jeevs.interface          # terminal chat with Prime
#   you> Add a health check endpoint
#   Prime: Understood — "Add a health check endpoint". I'll plan this…
#   you> /timeline     /progress     /dashboard     /approvals     /quit
```
