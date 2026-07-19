# Jeevs Software

![release](https://img.shields.io/badge/release-v1.0.0--rc1-blue)
![python](https://img.shields.io/badge/python-3.11%2B-blue)
![tests](https://img.shields.io/badge/tests-1096%20passing-brightgreen)
![certification](https://img.shields.io/badge/certification-GO-brightgreen)
![license](https://img.shields.io/badge/license-Proprietary-lightgrey)

**An AI Software Engineering Operating System.**

Jeevs is a permanent engineering platform: an operating system whose job is to
take software engineering work — websites, mobile apps (Android and Flutter),
Python/FastAPI backends, AI systems, automation — from request to verified,
production-grade delivery. The user interacts with one interface, **Prime, the
Executive Engineering Director**, who coordinates a team of 35 specialist
agents. The repository now spans the full stack: **the operating system**
(the kernel and sixteen subsystems every agent operates through), **Prime**
and **the engineering organization**, **the skill library** and **specialist
implementations**, **engineering intelligence** and **the plugin runtime**,
**the enterprise control plane** (durable persistence, real model and cloud
providers, and the FastAPI/CLI/SDK surfaces), **the autonomy layer**, and —
as of Phase 6 — **the distributed, production-grade runtime**: coordinated
workers, distributed memory and artifacts, scheduling, enterprise security,
and deployment. The phase roadmap below tracks how each layer was built on the
stable contracts beneath it.

## Why an operating system, not a script

Agents come and go; the platform is permanent. Everything durable about an
engineering organization — its authority rules, its memory, its budgets, its
quality bar, its methods — lives in the OS, not in any individual worker.
Phase 1 therefore fixes the contracts: an agent added in Phase 2 gets its
context from the context engine, spends from the token ledger, acts through
governed hooks, delivers through quality gates, and leaves its experience in
memory. No agent defines its own rules.

## The subsystems

| Subsystem | Package | One-line purpose |
|---|---|---|
| Kernel | `jeevs.kernel` | Boot lifecycle, subsystem registry, health |
| Configuration | `jeevs.config` | Layered, typed, fail-fast configuration |
| Event system | `jeevs.events` | Async bus announcing every state change |
| Hook system | `jeevs.hooks` | Interception around every privileged action |
| Governance | `jeevs.governance` | Allow / deny / escalate policy engine |
| Context engine | `jeevs.context` | Assembles what each model call sees |
| Memory engine | `jeevs.memory` | Episodic / semantic / procedural memory |
| Token engine | `jeevs.tokens` | Budgets, spend ledger, compaction triggers |
| Workflow engine | `jeevs.workflow` | Typed, resumable multi-step execution |
| Model routing | `jeevs.routing` | Task class → model with fallback chains |
| Plugin system | `jeevs.plugins` | Manifest-gated capability extensions |
| Skill system | `jeevs.skills` | Versioned, reusable procedures |
| Knowledge system | `jeevs.knowledge` | Curated engineering reference index |
| Metrics system | `jeevs.metrics` | Counters, gauges, histograms |
| Verification | `jeevs.verification` | Evidence-based claim checking |
| Quality system | `jeevs.quality` | Gates that block substandard output |
| Prime | `jeevs.prime` | The Executive Engineering Director: plans, delegates, verifies, decides, coordinates, reports — never implements |

## Documentation

Start with [`docs/architecture/overview.md`](docs/architecture/overview.md)
for how the pieces fit, then:

- [`docs/architecture/repository-structure.md`](docs/architecture/repository-structure.md) — what lives where and why
- [`docs/architecture/runtime.md`](docs/architecture/runtime.md) — kernel, boot order, request flow
- [`docs/architecture/governance.md`](docs/architecture/governance.md) — authority model and Prime's role
- [`docs/subsystems/`](docs/subsystems/) — one production document per subsystem

The engineering identity of the platform — its DNA, constitution,
philosophies, decision framework, and the fifteen standards rulebooks —
lives in [`knowledge/`](knowledge/README.md), where the knowledge system
indexes it as the highest-authority context for every future task.

## Installation

Requires Python 3.11+.

```bash
pip install -e ".[dev]"        # library + dev tooling
pip install -e ".[api,dev]"    # + the FastAPI control plane (later phase)
```

Configuration lives in [`jeevs.config.yaml`](jeevs.config.yaml); every key is
documented there and validated at boot. Runtime state is written under
`.jeevs/` (git-ignored).

## Phase roadmap

1. **Phase 1 — complete** — operating system architecture: kernel, subsystem
   contracts, reference implementations, governance model, full
   documentation, and the engineering DNA / standards library under
   `knowledge/`.
2. **Phase 2 — complete** — Prime, the Executive Engineering Director
   (`jeevs/prime/`, [`docs/subsystems/prime.md`](docs/subsystems/prime.md)):
   the directive pipeline (assess → plan → approve → execute → verify →
   report), structural conduct enforcement, escalation to the operator, and
   the specialist seam — with the test suite in `tests/`.
3. **Phase 2.5 — complete** — the Engineering Organization
   (`jeevs/organization/`,
   [`docs/architecture/organization.md`](docs/architecture/organization.md)):
   6 divisions, 14 departments, 35 single-responsibility specialists with a
   validated registry, deterministic step routing, two-level dormancy, and
   spec-driven budgets — bound to Prime through its existing registry.
4. **Phase 3A — complete** — the engineering skill library (`skills/`,
   [`docs/architecture/skill-library.md`](docs/architecture/skill-library.md)):
   38 versioned, technology-specific skill packages on the unmodified
   Phase 1 skill contract, with a validating registry
   (`jeevs.skills.library`), dependency-ordered composition, compatibility
   intersection, and full organization coverage.
5. **Phase 3B — complete** — specialist implementations (`jeevs/agents/`,
   [`docs/architecture/specialist-implementations.md`](docs/architecture/specialist-implementations.md)):
   all 35 specialists as production `StepExecutor`s on one shared,
   budget-metered, evidence-enforcing lifecycle, with capabilities and
   cognition injected behind interfaces.
6. **Phase 3C — complete** — the plugin runtime and engineering
   intelligence
   ([`docs/architecture/intelligence-and-plugins.md`](docs/architecture/intelligence-and-plugins.md)):
   governed, health-tracked capability dispatch with real local providers;
   versioned resource observations, the analytics engine, dashboards, and
   the approval-gated improvement pipeline.
7. **Phase 4 — complete** — the enterprise control plane and ecosystem
   ([`docs/control-plane/architecture.md`](docs/control-plane/architecture.md)):
   durable persistence behind the frozen store protocols
   (`jeevs/persistence/`), real model providers — Anthropic via the official
   SDK, OpenAI-compatible, Gemini — with routing, retry, fallback, health,
   and cost (`jeevs/providers/`), real cloud provider clients
   (`jeevs/cloud/`), the `JeevsPlatform` composition root with identity,
   encrypted secrets, layered settings, and project/workspace/session
   management (`jeevs/platform/`), the FastAPI control plane with REST, SSE,
   and WebSocket surfaces (`jeevs/api/`), the `jeevs` CLI (`jeevs/cli.py`),
   and the `JeevsClient` SDK (`jeevs/sdk.py`) — all composing the frozen OS,
   Prime, organization, skills, specialist implementations, intelligence,
   and plugin runtime without changing any of them.
8. **Phase 5 — complete** — the autonomy layer (`jeevs/autonomy/`,
   [`docs/autonomy/architecture.md`](docs/autonomy/architecture.md)): Jeevs
   as an autonomous engineering operating system — a goal→plan planner, a
   cancel/rollback/priority execution orchestrator, a tiered memory manager,
   a durable replayable event log, tracing/timeline telemetry, a declarative
   (YAML/JSON/Python) workflow engine with a sandboxed condition evaluator, a
   plugin marketplace foundation with real Ed25519 signatures, and an
   advisory learning layer that never trains a model — all composing the
   frozen contracts, and wired together by the `AutonomyRuntime` composition
   root without changing any prior layer.
9. **Phase 6 — complete** — the distributed, production-grade operating system
   (`jeevs/distributed/`, `jeevs/collaboration/`, `jeevs/artifacts/`,
   `jeevs/security/`, `deploy/`,
   [`docs/distributed/architecture.md`](docs/distributed/architecture.md)):
   a distributed runtime — durable claim-based work queue, worker registry
   with heartbeats and discovery, worker nodes, and a coordinator with
   pull-based load balancing and failover recovery — coordinating over the
   frozen persistence and event contracts; multi-agent collaboration
   (delegation, peer review, consensus, ownership, shared workspace) that
   coordinates the frozen specialists and never duplicates one; distributed
   memory (replication, journal, incremental sync, conflict resolution,
   distributed cache) over the frozen memory contract; a production scheduler
   (cron/interval/delayed jobs with dependencies, quotas, concurrency limits,
   and backpressure) built on a from-scratch cron matcher; a content-addressed
   artifact system with Ed25519 provenance, integrity/signature verification,
   and a validated lifecycle; human collaboration (approvals, reviews,
   escalation) on Prime's requester ≠ resolver discipline; enterprise security
   (fail-closed RBAC/ABAC, signed service identities with replay protection, a
   tamper-evident hash-chained audit log, durable quotas); and production
   deployment (a non-root health-checked Docker image, Kubernetes manifests
   with zero-downtime rolling updates and health probes, a Helm chart, and a
   disaster-recovery runbook) — every distributed capability runs on a single
   machine, and no frozen contract is changed.
10. **v1.0.0-rc1 — release candidate**
    ([`docs/RELEASE_v1.0.md`](docs/RELEASE_v1.0.md)): the complete architecture
    made **verifiably** production-ready. Production certification
    (`jeevs.certification`: architecture invariants, public-API compatibility
    against a committed baseline, deployment consistency, automated security
    certification), a reproducible benchmark laboratory (`jeevs.benchmarks`),
    chaos/resilience certification with honest recovery modes
    (`jeevs.resilience`), enterprise hardening (`jeevs.hardening`),
    observability over the existing telemetry (`jeevs.observability`),
    CI-verified runnable examples and a cookbook (`examples/`,
    `docs/cookbook/`), the plugin ecosystem (`jeevs.ecosystem`: scaffolding,
    registry, sample plugin), and release engineering (`jeevs.release`: SemVer,
    a real SBOM, reproducible Ed25519-signed build manifests) — all rolled up
    by a v1.0 release-candidate orchestrator that runs every certification and
    emits a GO/NO-GO decision. Nothing is fabricated; every guarantee is backed
    by an executable command, and no frozen contract from Phases 1–6 is
    changed. 945+ passing tests.
11. **Enhancement phase — complete** — best-of-ecosystem ideas merged by
    composition ([`docs/enhancements/gap-analysis.md`](docs/enhancements/gap-analysis.md)):
    repository context packing (`jeevs.contextpack`, the Repomix idea —
    token-budgeted repo→LLM bundles with a code map and secret redaction) and
    **the Prime experience** (`jeevs.interface`,
    [`docs/enhancements/prime-experience.md`](docs/enhancements/prime-experience.md)):
    a conversational session with Prime, a live timeline/progress-tree/
    dashboard, approvals and interrupt, a terminal client, and an honest,
    pluggable "Hey Prime" voice pipeline (real orchestration + text/push-to-talk
    fallback; STT/TTS engines plug into seams — none fabricated). Jeevs's mature
    core (memory, skills, planning) was kept unchanged; only genuine gaps were
    enhanced. No frozen contract touched; no API/CLI/SDK change. 967+ passing
    tests.
12. **Autonomous delivery — complete** — Prime as a complete software
    engineering lead (`jeevs.delivery`,
    [`docs/subsystems/delivery.md`](docs/subsystems/delivery.md)): a product
    request ("build a modern Todo application") runs the full lifecycle —
    requirements engine (PRD with acceptance criteria, constraints,
    assumptions, risks), architecture mode (design + Prime's deterministic
    review before implementation), planning compiled onto the organization's
    real specialists, implementation through `Prime.handle()` unchanged,
    self-review (lint/security/docs floors plus real-command runners) with
    fix rounds dispatched back through Prime, a durable per-project workspace
    (artifacts, logs, timeline, checkpoints, phase-level resume, honest git
    commits), live phase narration, assembled deliverables (README,
    architecture with generated mermaid diagram, API docs, deployment guide,
    test report, release notes — from recorded state only), and a sign-off
    granted solely on enumerated, verified checks. Composes Prime's public
    API; no frozen contract touched. Demo: `python -m examples.delivery_todo`.
    1046 passing tests.
13. **Platform expansion — complete** — ten expansions composed onto the
    frozen architecture
    ([`docs/enhancements/platform-expansion.md`](docs/enhancements/platform-expansion.md)):
    the **knowledge platform** (`jeevs.knowledge` — concrete cited index,
    incremental/version-aware ingestion from markdown/repos-via-ContextPack/
    workspaces/OpenAPI/PDF-seam, cross-reference graph, freshness, context
    bridge), the **unified tool framework** (`jeevs.tools` — capabilities,
    permissions, auth, health, logging, retry, timeouts over existing
    providers/clients; 25-service adapter catalog; honest local **browser
    automation** with delivery-review integration), **multi-project
    management** (`ProjectPortfolio` — isolation + deliberate knowledge
    sharing), **autonomous background execution**
    (`BackgroundDeliveryService` over the frozen queue/scheduler — queued,
    scheduled, retried, notified, timeline-recorded), **delivery
    benchmarking** (`score_delivery` — evidence-weighted Engineering
    Quality Report on every delivery), the **learning system**
    (`DeliveryLearning` — Engineering/Prompt/Architecture Improvement
    Reports through the operator-gated pipeline), the **Command Center**
    (`jeevs.observability` — live panels, disconnected components
    disclosed), the **typed plugin platform** (`ExtensionHub` — nine
    validated extension kinds, hot load/unload), and the **mobile
    companion surface** (`CompanionFeed` — event-bus notifications, real
    approvals, push seam). 1096 passing tests; ruff clean; new code
    strict-mypy clean.
