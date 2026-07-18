# Distributed & Production Architecture (Phase 6)

Phase 6 evolves Jeevs from a single-node autonomous operating system into a
**distributed, production-grade** one: it coordinates multiple agents,
workers, and providers; shares memory and artifacts across processes;
schedules recurring work; enforces enterprise security; and ships with the
deployment artifacts to run in production. As in every prior phase, it does
so by **composing** the frozen Phase 1–5 contracts — the whole operating
system, Prime, organization, skills, agents, intelligence, plugin runtime,
persistence, providers, control plane, and autonomy layer are byte-identical
after this phase.

## The honesty principle

Distribution is easy to fake and worthless when faked. Phase 6 is explicit
about what is real and what requires infrastructure the code cannot conjure:

- **The coordination logic is real and tested.** Claim-based queues,
  heartbeats, discovery, load reporting, failover recovery, replication,
  consensus, scheduling, quotas, and signed identities are genuine algorithms
  with production tests. Every one runs on a single machine.
- **The transport is the platform's own durable state.** Workers, schedulers,
  and coordinators coordinate over the frozen persistence KV store and event
  bus. Point separate processes at the same SQLite (WAL) or PostgreSQL store
  and they share one queue and one registry — no bespoke network layer, no
  simulated RPC.
- **Cross-process atomicity is scoped honestly.** The in-process claim lock
  guarantees single-node correctness; genuinely concurrent multi-writer
  deployments need a transactional backend (PostgreSQL), which the persistence
  protocol already admits.
- **Deployment artifacts are production-ready files, honestly scoped.** The
  Dockerfile, Kubernetes manifests, and Helm chart are real and structurally
  validated; applying them requires a real container runtime or cluster.

## The reuse map

| Phase 6 capability | Reuses (frozen / prior phase) |
|---|---|
| Coordination transport | `jeevs.persistence` KV protocol, `jeevs.events.EventBus` |
| Distributed queue / registry / scheduler durability | the same KV store, WAL-backed |
| Multi-agent specialists | the frozen 35-specialist organization (never duplicated) |
| Human approvals | Prime's escalation discipline (requester ≠ resolver) |
| Distributed memory | the frozen `jeevs.memory.MemoryStore` contract |
| Artifact provenance / signatures | Ed25519 + SHA-256 (`jeevs.security.crypto`) |
| Security audit, secrets, identity | Phase 4 auth/secrets/audit, governance's fail-closed rule |
| Scheduled work → execution | the Phase 6A queue and Phase 5 orchestrator |

## The modules

```mermaid
flowchart TD
    subgraph runtime[Distributed runtime — 6A]
        Q[DistributedQueue] --> W1[WorkerNode]
        Q --> W2[WorkerNode]
        REG[WorkerRegistry] --- W1
        REG --- W2
        COORD[Coordinator] -->|submit| Q
        COORD -->|recover| Q
        COORD -->|reap| REG
    end
    SCHED[Scheduler — 6D] -->|due jobs| Q
    subgraph store[Shared durable state]
        KV[(persistence KV — SQLite WAL / Postgres)]
        BUS[(EventBus)]
    end
    Q --- KV
    REG --- KV
    SCHED --- KV
    COORD --- BUS
```

### 6A — Distributed runtime (`jeevs/distributed/`)

- **`DistributedQueue`** — durable, priority-ordered, claim-based work queue
  with capability matching and backpressure. `claim` is atomic per process
  (asyncio lock); tasks carry state, attempts, claimant, and result.
- **`WorkerRegistry`** — registration, heartbeats, capability advertisement,
  liveness/discovery, and dead-worker reaping on a heartbeat timeout.
- **`WorkerNode`** — registers, claims the highest-priority task it can run,
  executes it through an **injected handler** (real work only), reports the
  result, and drains gracefully on shutdown. Drivable one step at a time
  (`run_once`) or as a continuous loop (`run`).
- **`Coordinator`** — dispatch, discovery, load distribution, least-loaded
  routing, and the **recovery loop**: it reaps workers that stopped
  heartbeating and requeues the tasks they held, so no work is lost while the
  shared queue survives. Load balancing is *pull-based* — idle workers claim
  work, which balances without a central assigner.

### 6B — Multi-agent collaboration (`jeevs/collaboration/multiagent.py`)

Delegation, peer review, consensus voting, task ownership, a shared workspace
over the frozen memory contract, and collaborative planning. Every specialist
reference is validated against the frozen organization's known specialist set
(`_SpecialistScope`): the layer **coordinates existing specialists and never
invents new ones** — no specialist duplicates another.

### 6C — Distributed memory (`jeevs/distributed/memory.py`)

- **`ReplicatedMemoryStore`** — implements the frozen `MemoryStore` and fans
  every write to all replicas plus a durable journal.
- **`MemoryJournal`** — an append-only write log that gives the frozen store
  the version history and enumerate-all it never had.
- **`MemorySynchronizer`** — incremental, idempotent, conflict-resolving sync
  of a rebuilt replica to the journal's state.
- **`resolve_conflict`** — higher confidence wins; ties break by newer
  timestamp then record id. **`DistributedCache`** — TTL cache over the KV.

### 6D — Scheduler (`jeevs/distributed/scheduler.py`, `cron.py`)

Recurring (cron / interval), delayed, and one-shot jobs submitted onto the
Phase 6A queue. A from-scratch cron matcher (5-field, ranges/steps/lists,
POSIX day-of-month/day-of-week OR rule — no external dependency). Each `tick`
applies admission control: dependencies, rolling-window quotas, concurrency
limits, and backpressure — deterministic and driven by an injected clock.

### 6E — Artifact system (`jeevs/artifacts/`)

Content-addressed (SHA-256) blob storage (filesystem or KV) with dedup, a
versioned registry with provenance, Ed25519 signatures over canonical bytes,
integrity and signature verification, a validated lifecycle
(DRAFT→PUBLISHED→DEPRECATED→ARCHIVED), and dependency-closure tracking.

### 6F — Human collaboration (`jeevs/collaboration/human.py`)

Approvals, review threads, delegation, and escalation on top of Prime's
existing discipline: **requester ≠ approver ≠ resolver**. Notifications go
through a `NotificationSink` seam; the unconfigured sink reports
`delivered=False` honestly rather than pretending to send.

### 6G — Enterprise security (`jeevs/security/`)

- **`access`** — RBAC (roles → `resource:action` permissions, wildcards) and
  ABAC rules, combined **fail-closed** (`AccessController`): an ABAC deny wins
  first, then RBAC must grant.
- **`identity`** — service identities and Ed25519-signed requests with
  timestamp-skew replay protection.
- **`audit`** — a tamper-evident, hash-chained log whose `verify_integrity`
  pinpoints the first broken sequence.
- **`quota`** — durable fixed-window rate limits; a refused call consumes no
  budget. Secret rotation composes the Phase 4 vault rather than reimplementing
  it.

### 6H — Production deployment (`deploy/`)

A multi-stage, non-root, health-checked Docker image running the real
`jeevs.api:create_app`; a single-node compose file; raw Kubernetes manifests
(Deployment with zero-downtime `RollingUpdate`, three `/api/v1/health` probes,
Service, HPA, PVC); a fully templated Helm chart; and a disaster-recovery
runbook. Structural tests assert the artifacts stay consistent with the API
surface. See [`deploy/README.md`](../../deploy/README.md) and
[`deploy/DISASTER_RECOVERY.md`](../../deploy/DISASTER_RECOVERY.md).

## What Phase 6 does *not* change

No frozen contract is modified. The distributed layer owns its own write
paths and composes the persistence, event, memory, and governance contracts
exactly as published. Every distributed capability degrades cleanly to a
single machine, which is how the test suite exercises all of it.
