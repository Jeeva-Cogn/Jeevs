# Jeevs Software

**An AI Software Engineering Operating System.**

Jeevs is a permanent engineering platform: an operating system whose job is to
take software engineering work — websites, mobile apps (Android and Flutter),
Python/FastAPI backends, AI systems, automation — from request to verified,
production-grade delivery. The user interacts with one interface, **Prime, the
Executive Engineering Director**, who will coordinate a team of specialist
agents. Prime and the specialists are **Phase 2**; this repository currently
contains **Phase 1: the operating system itself** — the kernel, the sixteen
subsystems every future agent must operate through, and the governance model
that keeps the whole machine accountable.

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
7. **Phase 4+** — the model-backed cognition/advisor providers (behind the
   existing seams), cloud provider bindings as environments arrive,
   persistence backends (SQLite implementations of the store protocols),
   and the FastAPI control plane.
