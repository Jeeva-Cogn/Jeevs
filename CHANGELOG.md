# Changelog

All notable changes to Jeevs are documented here. The format follows Keep a
Changelog and the project adheres to Semantic Versioning.

## Unreleased

### Added
- Multi-provider AI support with automatic discovery, routing, and
  failover ([`docs/providers.md`](docs/providers.md)) — additive on the
  existing provider layer; Prime, the delivery pipeline, and every frozen
  contract untouched:
  - `jeevs.providers.catalog`: 14 declared providers (Anthropic, xAI/Grok,
    OpenAI, Gemini, OpenRouter, GitHub Models, DeepSeek, Qwen, Mistral,
    Cohere, Groq, Together, Fireworks, Hugging Face) with env vars,
    endpoints, and recommended models — all overridable via
    `JEEVS_<ID>_MODEL` / `JEEVS_<ID>_BASE_URL`, no code changes.
  - `jeevs.providers.discovery`: `discover()` initializes only providers
    whose keys are set (skips-with-reason otherwise); `ProviderDirectory`
    with priority (JEEVS_PROVIDER → configured catalog order → optional
    latency/cost policies), cross-provider failover chains, on-demand real
    health checks and benchmarks; `AutoCognition` feeds the frozen
    cognition seam with per-call failover so sessions survive a provider
    dying mid-way.
  - No-provider mode: nothing crashes; generation requests raise a clear
    message listing every supported provider and variable.
  - CLI: `jeevs providers [list|current|health|benchmark|switch|auto]`
    (keys never displayed); `.env.example`; `docs/providers.md`.
  - 21 new hermetic tests covering single/multi provider, failover,
    missing provider, invalid key, rate limiting, timeout, recovery, and
    session continuity (suite: 1117).
- Platform expansion — ten additive expansions composed onto the frozen
  architecture ([`docs/enhancements/platform-expansion.md`](docs/enhancements/platform-expansion.md)):
  - Knowledge platform (`jeevs.knowledge.platform` / `.sources`): the first
    concrete `KnowledgeIndex` implementation (honest lexical scoring),
    incremental + version-aware ingestion with citations and source
    attribution, project scoping with deliberate sharing, cross-reference
    graph, freshness tracking; sources: markdown trees, repositories via
    ContextPack (selection + secret redaction inherited), delivery
    workspaces, OpenAPI/Swagger, PDFs via injected extractor; a
    `ContextSource` bridge into the context engine.
  - Unified tool framework (`jeevs.tools`): `ToolAdapter` with declared
    capabilities, permissions, auth state, health, event-bus logging,
    bounded retry, and timeouts; `ToolRegistry` auto-selection; adapters
    over existing plugin providers and cloud clients; a declared
    25-service integration catalog with honest unconfigured states.
  - Browser automation (`jeevs.tools.browser`): a driver protocol, a real
    dependency-free local-HTML automaton (navigation, forms, clicks,
    downloads, DOM, honest text snapshots), delivery-review integration
    (`PageCheckRunner`), and an honest optional-Playwright loader.
  - Multi-project management (`jeevs.delivery.portfolio`): isolated
    workspaces/rosters/knowledge scopes per project, delivery history with
    quality confidence, explicit knowledge sharing.
  - Background execution (`jeevs.delivery.background`): queued and
    scheduled deliveries over the frozen distributed queue/scheduler, with
    checkpoint-recovery resume jobs, retries, notifications, and full
    timeline visibility.
  - Delivery benchmarking (`jeevs.delivery.quality_report`):
    evidence-weighted Engineering Quality Report on every delivery
    (unmeasured dimensions disclosed, never inflated), written into the
    workspace and carried on `DeliveryReport.quality`.
  - Learning system (`jeevs.intelligence.delivery_insights`): delivery
    observations aggregated into Engineering/Prompt/Architecture
    Improvement Reports; proposals travel the existing operator-gated
    improvement pipeline — nothing self-applies.
  - Command Center (`jeevs.observability.command_center`): one live view
    over Prime, projects, background jobs, knowledge, tools, and learning;
    disconnected panels disclosed.
  - Typed plugin platform (`jeevs.plugins.extensions`): nine validated
    extension kinds with version/permission/dependency/compatibility/
    documentation checks and dependent-safe hot unload.
  - Mobile companion surface (`jeevs.interface.companion`): event-bus
    notification feed, truthful push seam, Prime's real approval surface,
    project status snapshot; client design in
    [`docs/enhancements/mobile-companion.md`](docs/enhancements/mobile-companion.md).
  - 50 new tests (suite: 1096); ruff clean; new modules strict-mypy clean.
- Autonomous delivery layer (`jeevs.delivery`,
  [`docs/subsystems/delivery.md`](docs/subsystems/delivery.md)): Prime runs a
  product request end to end — requirements engine (PRD or clarification
  questions; deterministic floor + model-backed analyst behind one seam),
  architecture mode (design with modules/API contracts/schema/folders/
  deployment plan, reviewed deterministically by Prime and revised until
  approved), delivery planning compiled onto the organization's specialists
  via `work_item_for`, implementation through the unchanged `Prime.handle()`
  pipeline, self-review of the real workspace (syntax lint, named-pattern
  security scan, documentation presence, arbitrary real commands) with fix
  objectives dispatched back through Prime, per-project workspaces with
  artifacts/logs/timeline/checkpoints and phase-level resume, live phase
  narration from the real event bus, deliverable assembly from recorded
  state (README, ARCHITECTURE.md with generated mermaid diagram, API.md,
  DEPLOYMENT.md, TEST_REPORT.md, RELEASE_NOTES.md), and a delivery sign-off
  granted only on enumerated verified checks. Keyless end-to-end demo:
  `python -m examples.delivery_todo`. 39 new tests (suite: 1046).

## 1.0.0-rc1 — 2026-07-18

First v1.0 release candidate. The architecture (Phases 1–6) is complete and
frozen; this release makes it verifiably production-ready.

### Added
- Production certification framework (`jeevs.certification`): architecture
  invariants, public-API compatibility against a committed baseline,
  configuration/plugin/provider compatibility, deployment verification, and
  automated security certification — all machine-readable, CI-runnable via
  `python -m jeevs.certification`.
- Benchmark laboratory (`jeevs.benchmarks`): a reproducible measurement
  harness and real subsystem benchmarks; every number is measured, none
  fabricated.
- Resilience certification (`jeevs.resilience`): chaos testing that injects
  real faults and records honest recovery modes (automatic/manual/none).
- Enterprise hardening (`jeevs.hardening`): load-shedding concurrency guard,
  honest timeout, bounded retry, token bucket, and circuit breaker.
- Observability (`jeevs.observability`): one pane of glass over the Phase 5E
  telemetry — cost analytics, dashboards, timelines, and span Gantt charts.
- Developer experience: nine runnable, CI-verified examples plus a doctor,
  and a cookbook (`docs/cookbook/`).
- Ecosystem (`jeevs.ecosystem`): plugin scaffolding, an official multi-version
  registry, and a sample plugin.
- Release engineering (`jeevs.release`): SemVer tooling, a real CycloneDX
  SBOM, reproducible build manifests, and Ed25519-signed artifacts.

### Security
- Automated security certification: RBAC fail-closed, Ed25519 signed-request
  verification, tamper-evident audit-chain checks, vault encryption-at-rest,
  and fuzz/injection testing of the sandboxed evaluator and cron parser.
- Ed25519-signed, verifiable build manifests for tamper-evident releases.

### Changed
- No breaking API/CLI/SDK changes. Every frozen contract from Phases 1–6 is
  preserved byte-for-byte; the compatibility certification enforces this.
