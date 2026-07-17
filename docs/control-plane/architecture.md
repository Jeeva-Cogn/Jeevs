# Control Plane & Ecosystem Architecture (Phase 4)

Phase 4 completes Jeevs into a runnable platform. Phases 1–3 built the
operating system, Prime, the organization, the skill library, the
specialist implementations, and the plugin runtime — everything needed to
*take* engineering work, but nothing that lets a person or program *submit*
it, no durable storage, and no real model or cloud backends. Phase 4 adds
exactly those, and nothing that changes what came before: the OS, Prime,
the organization, the skills, the specialist implementations, the
intelligence layer, and the plugin runtime are byte-identical after this
phase. Everything here **composes** the frozen architecture from above.

## The one composition, three surfaces

```mermaid
flowchart TD
    subgraph surfaces[Surfaces]
        API[FastAPI control plane<br/>jeevs.api]
        CLI[CLI — jeevs.cli]
        SDK[Python SDK — jeevs.sdk]
    end
    subgraph platform[jeevs.platform.JeevsPlatform — the composition root]
        PRIME[Prime + governed organization<br/>35 specialists, real bundles]
        SVC[Control-plane services:<br/>auth · secrets · settings · projects ·<br/>workspaces · sessions · events · intelligence]
    end
    subgraph foundation[Platform services — Phase 4A]
        PERS[Persistence<br/>jeevs.persistence]
        MODELS[Model providers<br/>jeevs.providers]
        CLOUD[Cloud providers<br/>jeevs.cloud]
    end
    subgraph frozen[Frozen OS — Phases 1–3, unchanged]
        OS[kernel + 16 subsystems]
        PL[plugin runtime]
        INT[engineering intelligence]
    end

    API --> platform
    CLI --> platform
    SDK --> platform
    platform --> foundation
    platform --> frozen
    MODELS -.model-backed cognition.-> frozen
    CLOUD -.capability providers.-> PL
    PERS -.durable stores.-> OS
```

`JeevsPlatform` (`jeevs/platform/platform.py`) is the single object that
builds and owns a running deployment: durable persistence behind the frozen
store protocols, Prime on the standard services, the plugin runtime hosting
the fifteen real capability bundles, all 35 specialists bound with governed
kits, intelligence collecting from the bus, the event bridge, and the
control-plane services. The FastAPI app, the CLI, and the SDK's local mode
are three ways to drive *this one object*. There is no second orchestrator
and no bypass path — every surface goes through the platform, which goes
through Prime, which goes through the OS.

## Why a platform layer, not endpoints on the OS

The frozen invariant forbids reaching into the OS. So Phase 4 never edits a
subsystem; it satisfies the seams the earlier phases left open:

| Seam (frozen) | Phase 4 supplies |
|---|---|
| `MemoryStore` / `RunStore` protocols | `SqliteMemoryStore` / `SqliteRunStore` (durable, crash-recovering) |
| `CognitionProvider` (specialists) | `ModelCognitionProvider` over real model providers |
| `ClaudeCodeProvider` (plugin runtime) | `ModelGenerationBackend` |
| `PROVIDER_INTERFACES` (plugin runtime) | real GitHub/Supabase/Firebase/AWS/… clients |
| `ImplementationRegistry` + `bind_to_prime` | governed binding of all 35 specialists |
| Event bus subscription | `EventStreamBridge` for SSE/WebSocket |
| Prime's public `handle(objective)` | the platform's submit/track/report loop |

Every one of these is a public contract the OS already exposed. The
platform is the first consumer that wires them to real backends instead of
reference stubs — which is exactly what "operating system" promised in
Phase 1: agents and infrastructure plug into stable contracts; they do not
redefine them.

## Directive flow through the control plane

```mermaid
sequenceDiagram
    participant C as Client (SDK/CLI/HTTP)
    participant A as jeevs.api
    participant P as JeevsPlatform
    participant PR as Prime (frozen)
    participant S as Specialists (governed kits)
    C->>A: POST /directives (execute scope)
    A->>P: submit(objective)
    P->>PR: handle(objective) — background task
    PR->>S: delegate steps (tagged, gated, budgeted)
    S-->>PR: claims + evidence (or honest failure)
    PR-->>P: EngineeringReport
    Note over P: intelligence ingests; events fan out
    C->>A: GET /directives/{id} (poll) or /events/stream
    A-->>C: state → report
```

The API accepts a directive and returns immediately; Prime runs it as a
background task exactly as its own pipeline dictates (assess → plan →
approve → execute → verify → report). The client polls the submission or
streams events. When Prime escalates, work pauses until an operator
resolves it through `POST /escalations/{id}/resolve` — and the resolver
recorded is the human key's identity, never Prime, so the OS's
`SelfResolutionError` guard sees a genuine external authority.

## Honesty, preserved end to end

The honesty rule that governed Phases 3B/3C governs Phase 4 too:

- **Real where verifiable.** The fifteen capability bundles
  (`jeevs/platform/bundles.py`) run real tools — pytest, git, secret
  scanning, link checking, OpenAPI structural validation. Where a backing
  tool or credential is absent (no `flutter`, no Postgres DSN, no model
  key), the call returns a **failed** result naming the missing dependency.
  A specialist fails honestly rather than passing on fabricated evidence.
- **No fabricated numbers.** Cost estimates come only from published rates;
  unknown rates return `None`. Token usage flows back from real provider
  responses. Percentiles come from load tools' output, never invented.
- **Failures are results, not exceptions,** across every provider and
  bundle, so health tracking and governance see every outcome.

A platform booted without an `ANTHROPIC_API_KEY` still starts, serves its
whole inventory, and runs every read command; only *generation* fails, with
a message naming exactly what to configure. That is the design working, not
a limitation to hide.

## Package map

| Package | Role |
|---|---|
| `jeevs.persistence` | KV contract + in-memory/file/SQLite backends; durable memory/run stores; backend registry |
| `jeevs.providers` | model-provider protocol; Anthropic (official SDK) / OpenAI-compatible / Gemini; routing, retry, fallback, health, cost; cognition adapters |
| `jeevs.cloud` | real clients for the frozen provider contracts + six deployment platforms; validated registry |
| `jeevs.platform` | capability bundles, governed assembly, control-plane services, the `JeevsPlatform` composition root |
| `jeevs.api` | the FastAPI control plane (REST + SSE + WebSocket + health/metrics) |
| `jeevs.cli` | the `jeevs` command-line interface |
| `jeevs.sdk` | the `JeevsClient` (local + remote modes) |

## What is deliberately *not* here

- **Prime cannot resume mid-run.** Its public API takes an objective and
  returns a report; it exposes no "continue from step N". Session recovery
  therefore recovers *unfinished submissions and checkpoints*, and the run
  store reconstructs saved runs — but a directive that was mid-flight when
  the process died is reported as such, not silently resumed inside Prime.
  Faking resumption would require editing the frozen pipeline.
- **Nothing updates automatically.** The intelligence improvement pipeline
  still produces proposals for human application; `jeevs update` says so
  and points at `jeevs improve`. Auto-application would violate the Phase
  3C invariant that no code writes to `knowledge/` or `skills/`.
- **Distributed persistence is a seam, not a claim.** PostgreSQL, Redis,
  and object storage register through `PersistenceRegistry` when a
  deployment can verify them; the shipped backends are the three whose
  factories build working stores (memory, file, sqlite). A registry entry
  is honest only when it runs.
