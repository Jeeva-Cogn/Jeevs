# Jeevs OS Documentation

Documentation for the Jeevs Software operating system. Everything here
describes what is actually in the `jeevs/` package — code and documentation
are kept in lockstep, and a divergence between them is a bug in one of the
two.

## Reading order

Start with the architecture, then descend into subsystems as needed:

1. [`architecture/overview.md`](architecture/overview.md) — the four planes
   (authority, resource, execution, learning), the quality boundary, and the
   seven design invariants. **Read this first.**
2. [`architecture/repository-structure.md`](architecture/repository-structure.md)
   — what lives where, runtime vs. committed directories, the rules for
   adding anything new.
3. [`architecture/runtime.md`](architecture/runtime.md) — the kernel, the
   canonical boot order and its reasoning, the anatomy of a request,
   concurrency, health, shutdown.
4. [`architecture/governance.md`](architecture/governance.md) — the chain of
   authority, the risk model, decision semantics, enforcement via hooks, and
   Prime's role in Phase 2.
5. [`architecture/organization.md`](architecture/organization.md) — the
   engineering organization (Phase 2.5): divisions, departments, specialist
   routing, dormancy, and the Prime binding; the full per-specialist
   reference is the generated
   [`architecture/organization-directory.md`](architecture/organization-directory.md).
6. [`architecture/skill-library.md`](architecture/skill-library.md) — the
   engineering skill library (Phase 3A): package anatomy, the registry,
   safe composition, and the organization bridge; the generated
   [`architecture/skill-dependency-graph.md`](architecture/skill-dependency-graph.md)
   shows the dependency edges.
7. [`architecture/specialist-implementations.md`](architecture/specialist-implementations.md)
   and [`architecture/intelligence-and-plugins.md`](architecture/intelligence-and-plugins.md)
   — the specialist executors (Phase 3B) and the plugin runtime plus
   engineering intelligence (Phase 3C).
8. [`control-plane/architecture.md`](control-plane/architecture.md) — the
   enterprise control plane and ecosystem (Phase 4): the platform
   composition root and its three surfaces, and the platform-service,
   model-provider, and cloud-provider layers.

## The autonomy layer (Phase 5)

Jeevs as an autonomous engineering operating system — planning, executing,
monitoring, recovering, learning, and coordinating multi-step work by
composing the frozen contracts.

- [`autonomy/architecture.md`](autonomy/architecture.md) — the reuse
  principle, the eight modules (planner, orchestrator, memory, event log,
  telemetry, declarative workflows, marketplace, learning), and the
  `AutonomyRuntime` composition root.

## The distributed, production-grade runtime (Phase 6)

Jeevs coordinated across workers, processes, and deployments — a distributed
runtime, multi-agent and human collaboration, distributed memory and
artifacts, scheduling, enterprise security, and production deployment — all
composing the frozen contracts. Every distributed capability runs on a single
machine.

- [`distributed/architecture.md`](distributed/architecture.md) — the honesty
  principle (real coordination logic over the platform's own durable
  transport, no simulated distribution), the reuse map, the eight modules
  (6A distributed runtime, 6B multi-agent collaboration, 6C distributed
  memory, 6D scheduler, 6E artifacts, 6F human collaboration, 6G security,
  6H deployment), and how each degrades cleanly to one machine.
- [`../deploy/README.md`](../deploy/README.md) and
  [`../deploy/DISASTER_RECOVERY.md`](../deploy/DISASTER_RECOVERY.md) — the
  deployment artifacts and the recovery runbook.

## Control plane, CLI, SDK, and ecosystem (Phase 4)

The runnable platform over the frozen OS. Reference documents:

- [`control-plane/architecture.md`](control-plane/architecture.md) — how
  the platform composes the frozen architecture; the one composition, three
  surfaces.
- [`control-plane/api-reference.md`](control-plane/api-reference.md) — every
  REST/streaming endpoint, scopes, and status codes.
- [`control-plane/cli-reference.md`](control-plane/cli-reference.md) — the
  `jeevs` command-line interface.
- [`control-plane/sdk-guide.md`](control-plane/sdk-guide.md) — the
  `JeevsClient` Python SDK, local and remote modes.
- [`control-plane/provider-guide.md`](control-plane/provider-guide.md) —
  real model and cloud provider integration.
- [`control-plane/deployment-guide.md`](control-plane/deployment-guide.md) —
  running, configuring, and operating a deployment.
- [`control-plane/security-guide.md`](control-plane/security-guide.md) —
  identity, secrets, audit, and the structural security properties.

## Subsystem documents

One production document per subsystem, in boot order. Each covers: purpose,
position in the OS, the contract (types and protocols), runtime behavior,
interactions, design rules, and its phase roadmap.

| # | Document | Package |
|---|---|---|
| 1 | [`subsystems/configuration.md`](subsystems/configuration.md) | `jeevs.config` |
| 2 | [`subsystems/event-system.md`](subsystems/event-system.md) | `jeevs.events` |
| 3 | [`subsystems/hook-system.md`](subsystems/hook-system.md) | `jeevs.hooks` |
| 4 | [`subsystems/metrics-system.md`](subsystems/metrics-system.md) | `jeevs.metrics` |
| 5 | governance → covered in [`architecture/governance.md`](architecture/governance.md) | `jeevs.governance` |
| 6 | [`subsystems/token-engine.md`](subsystems/token-engine.md) | `jeevs.tokens` |
| 7 | [`subsystems/memory-engine.md`](subsystems/memory-engine.md) | `jeevs.memory` |
| 8 | [`subsystems/knowledge-system.md`](subsystems/knowledge-system.md) | `jeevs.knowledge` |
| 9 | [`subsystems/context-engine.md`](subsystems/context-engine.md) | `jeevs.context` |
| 10 | [`subsystems/model-routing.md`](subsystems/model-routing.md) | `jeevs.routing` |
| 11 | [`subsystems/skill-system.md`](subsystems/skill-system.md) | `jeevs.skills` |
| 12 | [`subsystems/plugin-system.md`](subsystems/plugin-system.md) | `jeevs.plugins` |
| 13 | [`subsystems/workflow-engine.md`](subsystems/workflow-engine.md) | `jeevs.workflow` |
| 14 | [`subsystems/verification-system.md`](subsystems/verification-system.md) | `jeevs.verification` |
| 15 | [`subsystems/quality-system.md`](subsystems/quality-system.md) | `jeevs.quality` |
| 16 | [`subsystems/prime.md`](subsystems/prime.md) | `jeevs.prime` |

The kernel itself (boot position 0, in effect) is documented in
[`architecture/runtime.md`](architecture/runtime.md).

## Documentation rules

- **No aspirational present tense.** What exists is described as existing;
  what a later phase adds is labeled with its phase. Every document ends
  with a phase roadmap for exactly this reason.
- **Contracts are quoted from code, not paraphrased into drift.** Type and
  protocol names in these documents match `jeevs/` exactly; renaming one
  renames the other in the same change.
- **Every document must justify a decision, not just describe it.** The
  test for these pages is that a future maintainer can reconstruct *why*
  the design is what it is.
