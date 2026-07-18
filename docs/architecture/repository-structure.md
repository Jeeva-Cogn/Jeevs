# Repository Structure

Every directory in this repository has exactly one purpose. This document is
the map; if a path is not listed here, it should not exist.

```
Jeevs-AI/
├── README.md                  Project front door: what Jeevs is, subsystem map
├── pyproject.toml             Package definition, dependencies, tool config
├── jeevs.config.yaml          This installation's reviewed configuration
├── .gitignore                 Excludes runtime state, caches, secrets
│
├── docs/                      All documentation (see docs/README.md)
│   ├── README.md              Documentation index and reading order
│   ├── architecture/          Cross-cutting design documents
│   │   ├── overview.md        The four planes and the design invariants
│   │   ├── repository-structure.md   This file
│   │   ├── runtime.md         Kernel, boot order, anatomy of a request
│   │   └── governance.md      Authority model, risk levels, Prime's role
│   └── subsystems/            One production document per subsystem (14)
│
├── knowledge/                 Curated knowledge tree (see knowledge/README.md)
│   ├── README.md              Layout, frontmatter convention, authority levels
│   ├── dna/                   Identity layer: engineering DNA, constitution,
│   │                          coding & architecture philosophy, decision framework
│   └── standards/             15 rulebooks with stable rule ids (REPO-n, PY-n, …)
│
└── jeevs/                     The operating system (Python package)
    ├── __init__.py            Package doc, version, canonical boot order
    ├── kernel/                Boot lifecycle, subsystem registry, health
    ├── config/                Schema (pydantic) + layered loader
    ├── events/                Event types, name catalog, async bus
    ├── hooks/                 Hook points, registry, chain executor
    ├── governance/            Risk levels, policies, decision engine
    ├── context/               Context items, sources, packing assembler
    ├── memory/                Memory kinds, records, store protocol
    ├── tokens/                Budgets, charges, ledger
    ├── workflow/              Specs, run state, executor/store protocols
    ├── routing/               Task classes, model profiles, router
    ├── plugins/               Manifest schema, capability set, lifecycle
    ├── skills/                Skill manifest, lifecycle, effectiveness stats
    ├── knowledge/             Domains, documents, chunks, index protocol
    ├── metrics/               Instruments, canonical names, registry
    ├── verification/          Claims, evidence, verifier registry
    ├── quality/               Severities, criteria, gates, gate registry
    ├── prime/                 The Executive Engineering Director (Phase 2):
    │                          directive state machine, advisor seam, decision/
    │                          planning/orchestration engines, coordinators,
    │                          escalation, conduct rules, reporting
    ├── organization/          The Engineering Organization (Phase 2.5):
    │                          validated blueprint data (catalog/ — 6 divisions,
    │                          35 specialists), registry with executable
    │                          self-review, Prime binding (dispatchers,
    │                          implementation seam), directory renderer.
    │                          Data consumed by Prime, not a kernel subsystem.
    ├── agents/                Specialist implementations (Phase 3B): the 15
    │                          capability interfaces, the cognition seam, the
    │                          shared SpecialistExecutor lifecycle, 35
    │                          procedures (procedures/), assembly factory
    ├── intelligence/          Engineering Intelligence (Phase 3C): versioned
    │                          observations, collector, analytics engine,
    │                          dashboard renderer, approval-gated improvement
    │                          pipeline. Observes public seams; never controls.
    │
    │                          — Phase 4: the runnable platform. Everything
    │                          below composes the frozen OS from above; no
    │                          subsystem, Prime, organization, skill, agent,
    │                          intelligence, or plugin-runtime file changes. —
    ├── persistence/           Durable stores behind the frozen protocols:
    │                          KV contract + memory/file/SQLite backends,
    │                          SqliteMemoryStore/SqliteRunStore, backend registry
    ├── providers/             Real model providers: Anthropic (official SDK),
    │                          OpenAI-compatible, Gemini; routing/retry/fallback/
    │                          health/cost service; cognition adapters for the seams
    ├── cloud/                 Real cloud clients for the frozen provider
    │                          contracts + six deployment platforms; validated
    │                          registry (GitHub, Supabase, Firebase, AWS/Azure/
    │                          GCloud via CLIs, Cloudflare, Railway, Render,
    │                          Vercel, Netlify, Neon)
    ├── platform/              The composition root (JeevsPlatform) + control-
    │                          plane services: capability bundles, governed
    │                          assembly, auth, secrets, settings, project/
    │                          workspace/session managers, event bridge
    ├── api/                   The FastAPI control plane: REST + SSE + WebSocket
    │                          routers, auth/security, app factory
    ├── cli.py                 The `jeevs` command-line interface
    ├── sdk.py                 The JeevsClient Python SDK (local + remote modes)
    │
    │                          — Phase 5: the autonomy layer. Composes every
    │                          frozen contract into autonomous behaviour; no
    │                          prior package changes. —
    ├── autonomy/              Autonomous OS layer: goal→plan planner,
    │                          cancel/rollback/priority orchestrator, tiered
    │                          memory manager, durable event log, telemetry/
    │                          tracing, declarative (YAML/JSON/Python) workflow
    │                          engine with a sandboxed evaluator, plugin
    │                          marketplace (Ed25519 signatures), advisory
    │                          learning layer, and the AutonomyRuntime
    │                          composition root.
    │
    │                          — Phase 6: distributed & production-grade.
    │                          Coordinates workers, memory, and artifacts over
    │                          the frozen durable transport; no prior package
    │                          changes. —
    ├── distributed/           Distributed runtime: claim-based DistributedQueue,
    │                          WorkerRegistry (heartbeats/discovery), WorkerNode,
    │                          Coordinator (load balancing + failover recovery),
    │                          Scheduler + cron matcher, and distributed memory
    │                          (replication, journal, sync, cache).
    ├── collaboration/         Multi-agent collaboration (delegation, peer
    │                          review, consensus, ownership, shared workspace —
    │                          coordinates the frozen specialists, never
    │                          duplicates one) and human collaboration
    │                          (approvals, reviews, escalation).
    ├── artifacts/             Content-addressed artifact store + versioned
    │                          registry with Ed25519 provenance, integrity/
    │                          signature verification, and a validated lifecycle.
    └── security/              Enterprise security: fail-closed RBAC/ABAC,
                               signed service identities with replay protection,
                               a tamper-evident hash-chained audit log, durable
                               quotas, and shared crypto primitives.

deploy/                        Production deployment (Phase 6H): a non-root,
                               health-checked Dockerfile, docker-compose,
                               Kubernetes manifests (zero-downtime rolling
                               updates + health probes), a Helm chart, and the
                               DISASTER_RECOVERY runbook.

skills/                        The engineering skill library (Phase 3A):
                               38 skill packages, each `<id>/skill.yaml`
                               (the Phase 1 manifest) + `library.yaml`
                               (dependencies, compatibility, lifecycle) +
                               `instructions.md` (ten canonical sections).
                               Loaded and validated by jeevs.skills.library.

tests/                         Unit and integration tests (pytest; asyncio
                               mode auto). tests/prime/ exercises the full
                               directive pipeline with stub specialists;
                               tests/organization/ proves registry integrity
                               and the Prime binding end to end;
                               tests/skills/ proves library validation and
                               safe composition.
```

Generated files (committed with their regeneration command, per REPO-4):
`docs/architecture/organization-directory.md` (from the organization
catalog, `python -m jeevs.organization.directory`) and
`docs/architecture/skill-dependency-graph.md` (from the skill library,
`python -m jeevs.skills.library`); tests fail if either drifts from its
source.

## Conventions inside `jeevs/`

- **One package per subsystem**, named exactly as in
  `jeevs.SUBSYSTEM_BOOT_ORDER`. Each package contains its implementation
  module(s) plus an `__init__.py` that re-exports the public contract and
  points to the subsystem's document. Import the package, not the internals:
  `from jeevs.tokens import TokenLedger`, never `from jeevs.tokens.engine
  import ...` in external code.
- **Contracts are `Protocol`s, data is frozen `dataclass`es** (or pydantic
  models where external input is parsed: configuration, plugin and skill
  manifests). Anything crossing a subsystem boundary is typed.
- **Docstrings carry architecture.** Each module's docstring states the
  design rules the code enforces; the matching document under
  `docs/subsystems/` explains the why at greater length. Code and doc must
  agree — a divergence is a bug in one of them.

## Directories that appear at runtime (never committed)

| Path | Created by | Contents |
|---|---|---|
| `.jeevs/memory/` | kernel boot | memory store files (SQLite in Phase 3) |
| `.jeevs/events/` | kernel boot | persisted event log for audit/replay |
| `.jeevs/metrics/` | kernel boot | flushed metric snapshots |
| `.jeevs/logs/` | kernel boot | verification evidence artifacts, run logs |

All are under `.jeevs/` (configurable via `kernel.state_dir`) and git-ignored.
Runtime state in version control is a deployment error.

## Directories reserved for later phases

These are *not* created in Phase 1 — empty directories are placeholders, and
this repository does not carry placeholders. They come into existence with
their first real content:

| Path | Phase | Purpose |
|---|---|---|
| `plugins/` | later | Installed directory plugins (`<id>/plugin.yaml` + package), discovered per `extensions.plugin_dirs` — third-party extensions; the first-party capability plugins are hosted by the runtime in code (Phase 3C) and composed with real backends (Phase 4) |

`jeevs/api/` arrived in Phase 4 as the FastAPI control plane, alongside
`jeevs/persistence/`, `jeevs/providers/`, `jeevs/cloud/`, `jeevs/platform/`,
`jeevs/cli.py`, and `jeevs/sdk.py` — all listed in the tree above. See
[`control-plane/architecture.md`](../control-plane/architecture.md).

## Rules for adding anything new

1. A new *subsystem* is an architecture change: it needs an entry in
   `SUBSYSTEM_BOOT_ORDER`, a package, a document under `docs/subsystems/`,
   and a row in this file — in the same change.
2. A new *capability kind* for plugins extends the closed `Capability` set in
   `jeevs/plugins/system.py` and its documentation — also an architecture
   change.
3. New *behavior within* a subsystem (a verifier, a gate, a policy, a context
   source) is ordinary development: implement the subsystem's protocol,
   register it, done. This asymmetry is deliberate — the OS surface is
   stable, the space inside it is open.
