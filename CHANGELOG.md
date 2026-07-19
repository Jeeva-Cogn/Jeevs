# Changelog

All notable changes to Jeevs are documented here. The format follows Keep a
Changelog and the project adheres to Semantic Versioning.

## Unreleased

### Added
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
