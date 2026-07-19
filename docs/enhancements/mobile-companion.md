# Mobile Companion — design

The companion is the phone-sized slice of the platform: notifications,
approvals, project status, interrupt/resume, chat, and a dashboard card.
The **entire server-side contract already exists and is tested** —
`jeevs.interface.CompanionFeed` — so the mobile client is a thin renderer
over real runtime state, never a second execution path.

## Server-side surface (implemented)

| Companion feature | Backing runtime component |
|---|---|
| Notifications | `CompanionFeed.attach(bus)` — the real event bus; directive/delivery/escalation events become prioritized `FeedItem`s the moment they fire |
| Push | `PushChannel` protocol; urgent items (failed directives, escalations) are pushed. `RecordingPushChannel` is the honest in-process default; APNs/FCM/webhook transports implement the protocol — Jeevs ships no pretend transport |
| Approvals | `pending_approvals()` reads Prime's live escalation registry; `approve()`/`reject()` resolve through `Prime.resolve_escalation` — all operator-surface rules apply (self-approval is structurally impossible) |
| Project status | `project_status()` — the portfolio's recorded state (deliveries, outcomes, quality confidence, checkpoints) |
| Timeline | the project workspace's append-only `timeline.jsonl`, served via the snapshot |
| Chat | pass-through to the existing `PrimeSession` (`say`, `status`, `narration`) — no second conversation path |
| Interrupt / resume | `PrimeSession.interrupt` / the delivery director's checkpoint `resume` |
| Dashboard card | `CompanionFeed.snapshot()` — one phone-screen JSON payload (feed head, approvals, projects, unread-urgent count) |

## Client design (deliverable for a future build)

- **Stack**: Flutter (the organization has flutter specialists and skills).
- **Screens**: Home (snapshot card), Feed (paged `FeedItem`s, filter by
  priority), Approvals (approve/reject with a required note), Projects
  (status + timeline), Chat (PrimeSession), Settings (push registration).
- **Transport**: the existing FastAPI control plane exposes the feed as
  JSON (`CompanionFeed.snapshot()` is already JSON-safe); push registration
  stores the device token with the injected `PushChannel` transport.
- **Voice**: reuses the existing voice pipeline seams (`jeevs.interface`
  STT/TTS engines); the phone microphone is just another engine.

## Honesty notes

- Push delivery status is truthful: a `PushChannel` implementation must
  report what its transport actually did.
- Nothing renders that is not backed by runtime state; a disconnected
  component shows as disconnected (same rule as the Command Center).
