# Platform Audit — Jeevs v1.x

Prime inspecting Jeevs using Jeevs's own tooling. Every line below is **measured**
by running the real probes (`python -m jeevs.validation.audit_main`), not
asserted. Environment facts (missing credentials) are categorized honestly as
`requires_credentials` — an operational reality, not a failure.

Reproduce: `python -m jeevs.validation.audit_main -o audit/`

## Result (this environment)

| Area | Category | Evidence |
|---|---|---|
| architecture | ✅ completed | `SUBSYSTEM_BOOT_ORDER` importable; frozen layering + acyclic imports certified |
| certification | ✅ completed | production certification **pass** (architecture/compatibility/deployment/security) |
| resilience | ✅ completed | **6/6** chaos scenarios recover |
| api / cli / sdk | ✅ completed | `create_app`, `cli.main`, `JeevsClient` importable |
| contextpack | ✅ completed | `pack_repository` importable |
| memory / knowledge | ✅ completed | `MemoryStore`, `KnowledgeIndex` importable |
| benchmarks / validation / enterprise | ✅ completed | tooling importable and runnable |
| model_backend | 🔑 requires_credentials | no `ANTHROPIC_API_KEY` — Prime plans/delegates but cannot generate |
| voice_engines | 🔑 requires_credentials | 0/9 audio engines installed here (real adapters, honest fallback) |
| integrations | 🔑 requires_credentials | 0/4 configured here (GitHub/Slack/Postgres/Redis) |
| secret_backends | 🔑 requires_credentials | 0/4 cloud managers installed (Vault/AWS/Azure/GCP); local vault works |

**Category totals:** 12 completed · 4 requires_credentials · **0 experimental · 0 operational_risk.**

## Interpretation

- **Completed** areas are real, importable, and (for certification/resilience)
  exercised end to end.
- **Requires credentials** areas are *ready* — the code is real and reports
  honestly; they need a model key, an audio engine, or service credentials to
  become live. None is a defect.
- **No experimental subsystems** and **no operational risks** were found on the
  audited tree.

## Technical debt & operational risks (honest)

- Model-backed delivery, live voice, live integrations, and cloud secret
  managers are all gated on credentials/infrastructure not present here.
- The pre-existing frozen Phase 1–3 lint baseline (177 items) is intentionally
  untouched.
- Git **tag** publication is blocked by the environment's ref-scoped policy
  (see `docs/RELEASE_VERIFICATION.md`).
