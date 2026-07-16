# Configuration System

**Package:** `jeevs/config/` · **Boot position:** 1st — everything else is
constructed from it.

## Purpose

One typed, validated tree — `JeevsConfig` — is the single source of truth for
every tunable in the OS. Subsystems receive their own section at construction
and never read files or environment variables themselves. The payoff: the
complete configuration surface of the OS is one schema file
(`jeevs/config/schema.py`), reviewable in a single diff.

## Layering

Precedence, lowest to highest:

| Layer | Where | Role |
|---|---|---|
| 1. Schema defaults | `schema.py` field defaults | a bare checkout boots with no config file at all |
| 2. Project file | `jeevs.config.yaml` at repo root | the committed, reviewed posture of this installation |
| 3. Environment | `JEEVS_<SECTION>__<FIELD>` variables | per-deployment overrides that must not be committed (e.g. `JEEVS_TOKENS__SESSION_BUDGET=500000`) |

The loader (`loader.py`) deep-merges the layers and validates the result once,
at boot. Values from the environment arrive as strings and are coerced by
pydantic to the field's declared type, so numeric and boolean overrides need
no custom parsing.

## Fail-fast validation

The schema is strict: every section sets `extra="forbid"`, so an unknown key
— typically a typo like `sesion_budget` — fails the boot with a precise
pydantic error instead of being silently ignored while the default applies.
An explicitly passed config path that does not exist is likewise a
`ConfigError`. The rule: **configuration problems surface at startup, never
mid-workflow.**

## Section map

Each section is owned by exactly one subsystem, documented in that
subsystem's page:

| Section | Consumer | Governs |
|---|---|---|
| `kernel` | kernel | instance name, `state_dir` (runtime state root), log level |
| `governance` | governance | escalation threshold, workspace root, decision auditing |
| `tokens` | token engine | session/task budgets, warn and compaction fractions |
| `context` | context engine | context ceiling, reserved output, relevance floor |
| `memory` | memory engine | retention, consolidation cadence, store backend |
| `routing` | model routing | default model, fallback permission and depth |
| `workflow` | workflow engine | concurrency, step timeout, retry ceiling |
| `extensions` | plugins + skills | discovery roots, trusted-plugin list |
| `knowledge` | knowledge system | knowledge roots, chunk sizing |
| `metrics` | metrics system | enablement, flush cadence |
| `quality` | quality system | blocking severity, evidence requirement |

## Design rules

1. **No hidden knobs.** A tunable not in the schema does not exist; ad hoc
   `os.environ` reads inside subsystems are a review-blocking defect.
2. **Defaults must work.** Every field's default is a sane production value;
   the committed `jeevs.config.yaml` restates them explicitly so the
   installation's posture is a reviewed document, not an implied one.
3. **Secrets are not configuration.** API keys and credentials never appear
   in the schema or the YAML file; they stay in the process environment under
   their providers' conventional names, read only by the component that uses
   them at the point of use.
4. **Runtime mutation is out of scope.** `JeevsConfig` is effectively frozen
   after boot; a changed file means a restart. Hot-reload, if ever needed, is
   a kernel feature added deliberately — not subsystems re-reading files.

## Failure modes

| Failure | Behavior |
|---|---|
| Unknown key / wrong type | `ConfigError` at boot, with the pydantic detail |
| Missing default file | Fine — schema defaults apply |
| Missing explicit file | `ConfigError` — an explicit path is a promise |
| Non-mapping YAML top level | `ConfigError` naming the file |

## Phase roadmap

Phase 1 ships the schema, loader, and layering complete. Later phases only
*add sections* (e.g. an `api` section for the FastAPI control plane) — the
mechanism does not change.
