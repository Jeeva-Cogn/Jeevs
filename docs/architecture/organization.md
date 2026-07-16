# The Engineering Organization

**Package:** `jeevs/organization/` · **Kind:** validated data + Prime binding
— *not* a kernel subsystem, and no OS or Prime contract was modified to host
it. **Directory:** the full per-specialist reference is the generated
[`organization-directory.md`](organization-directory.md) (source of truth:
`jeevs/organization/catalog/`).

## What this is

Prime's workforce, designed like an elite software company: **6 divisions,
14 departments, 35 specialists**, each owning exactly one responsibility.
Phase 2.5 ships the complete organizational blueprint and its runtime
integration; specialist *behavior* is Phase 3, arriving through the
`ImplementationRegistry` seam without touching anything built here.

```mermaid
flowchart TD
    OP[Operator] --> PRIME[Prime — Executive Engineering Director]
    PRIME --> ORG[Engineering Organization]
    ORG --> ARCH[Architecture & Documentation]
    ORG --> BE[Backend Engineering]
    ORG --> CL[Client Engineering]
    ORG --> INT[Intelligence]
    ORG --> QS[Quality & Security]
    ORG --> PLAT[Platform & Production]

    ARCH --> ARCH1[System Design — 2]
    ARCH --> ARCH2[Documentation — 1]
    BE --> BE1[Python Platform — 2]
    BE --> BE2[FastAPI Services — 3]
    BE --> BE3[Data Engineering — 2]
    CL --> CL1[Web Engineering — 3]
    CL --> CL2[Mobile Engineering — 5]
    INT --> INT1[AI Integration — 3]
    INT --> INT2[Efficiency — 2]
    QS --> QS1[Testing — 2]
    QS --> QS2[Analysis — 1]
    QS --> QS3[Security — 2]
    PLAT --> PLAT1[Delivery — 3]
    PLAT --> PLAT2[Reliability — 4]
```

## Division charters

| Division | Charter | Specialists |
|---|---|---|
| Architecture & Documentation | Settle contracts and schemas before implementation; record the result | api-contract-architect, data-model-architect, technical-documentation-engineer |
| Backend Engineering | Python-first services: typed domains, async correctness, contract-true FastAPI, identity, PostgreSQL performance and safe migration | python-domain-modeling, async-concurrency, fastapi-runtime, authentication-systems, authorization-access-control, database-query-optimization, schema-migration |
| Client Engineering | Web and mobile surfaces: design systems, state architecture, accessibility, Flutter rendering/state/interop, Android platform and performance | web-design-systems, frontend-state, web-accessibility, flutter-rendering, flutter-state-architecture, flutter-platform-channel, android-platform-integration, android-performance |
| Intelligence | AI as measured engineering: prompts, provider integration, retrieval — plus the platform's own context and token efficiency | prompt-systems, model-integration, retrieval-systems, context-optimization, token-optimization |
| Quality & Security | Adversarial assurance: test architecture, contract conformance, static analysis, threat modeling, supply chain | test-architecture, contract-testing, static-analysis, threat-modeling, dependency-integrity |
| Platform & Production | Ship and stay shipped: containers, CI, releases, observability, capacity, database operations, resilience | containerization, ci-pipeline, release-orchestration, observability, load-capacity, database-reliability, resilience |

## How execution flows

The organization changes nothing about Prime's pipeline — it slots into the
executor seam Prime already has:

```mermaid
sequenceDiagram
    participant O as Operator
    participant P as Prime
    participant D as Dispatcher (per task class)
    participant S as Specialist impl (Phase 3)
    participant V as Verification/Quality

    O->>P: Objective (work items via work_item_for)
    P->>P: assess → plan (spec budgets applied) → approve
    P->>D: activate dispatchers for the plan's task classes only
    loop each step
        P->>D: execute(step)  [governed, budgeted, hooked]
        D->>D: resolve exactly one specialist (tag or unique trigger)
        D->>S: instantiate on first use, delegate
        S-->>D: structured output: claims, usage, artifacts
        D-->>P: output + specialist_id
        P->>V: verify claims → evaluate gate
    end
    P->>D: deactivate all (dormant again)
    P->>O: Engineering Report
```

### Prime → Division → Department → Specialist routing

```mermaid
flowchart LR
    STEP[Plan step] --> TAGGED{tagged<br/>specialist:id?}
    TAGGED -- yes --> CHECK{task class<br/>matches?}
    CHECK -- yes --> SPEC[Specialist resolved]
    CHECK -- no --> ERR1[SpecialistRoutingError:<br/>fix the plan]
    TAGGED -- no --> TRIG{activation triggers<br/>in description}
    TRIG -- exactly one --> SPEC
    TRIG -- zero --> ERR2[SpecialistRoutingError:<br/>tag or refine]
    TRIG -- multiple --> ERR3[SpecialistRoutingError:<br/>never guess]
    SPEC --> IMPL{implementation<br/>registered?}
    IMPL -- yes --> RUN[Execute under spec budgets & gates]
    IMPL -- no --> ERR4[ImplementationMissingError:<br/>Phase 3 gap, named]
```

Routing is **deterministic and honest**: an explicit `[specialist:<id>]` tag
in the step description wins (with a task-class consistency check);
otherwise the step must match exactly one specialist's activation triggers,
which the registry validates as globally collision-free (145 phrases, zero
collisions). Ambiguity and gaps raise — the organization never guesses who
should do the work.

## Two-level dormancy

1. **Dispatcher level (Prime-owned, unchanged):** `bind_to_prime` registers
   one dispatcher per engineering task class (`organization:code_generation`
   etc.) in Prime's `SpecialistRegistry`. Prime activates only the classes a
   plan needs and deactivates them when the run ends — exactly its Phase 2
   behavior.
2. **Specialist level (organization-owned):** a dispatcher instantiates a
   specialist implementation only when a step actually routes to it, and the
   instances are released with the dispatcher at deactivation. A directive
   touching two specialists wakes two — the other thirty-three never exist
   as objects.

No specialist can execute outside this path, activate a peer, or receive
work except through a Prime-planned step. Handoffs between specialists are
plan edges (`depends_on`), which means every collaboration is budgeted,
governed, and recorded.

## Token and context policy at the seam

Each spec declares a reasoning tier and explicit budgets
(minimal 8k/12k · standard 16k/24k · deep 32k/48k context/total tokens,
with per-spec overrides). `work_item_for` writes those budgets into the
`WorkItem`, so Prime's *existing* planner and token engine enforce them —
per-step affordability, threshold events, and escalation on overrun all
work unchanged. Context follows the OS contract: pinned directive +
relevance-ranked knowledge and memory within the envelope; specialists
never see the full conversation. The inherited output contract
(`STANDING_ORDERS`) requires structured output — claims, usage, artifacts,
summary — and immediate stop on completion.

## Inheritance: declared once, duplicated nowhere

`FOUNDATIONS` (in `model.py`) lists what every specialist automatically
carries — DNA, constitution, philosophies, the fifteen standards, the
governance model, the runtime contracts. Specs contain only what is unique
to the specialist; the registry's completeness checks reject empty specs,
and review policy rejects restated standards (they would drift).

Model routing follows the same principle: specs declare a **task class and
capability requirements**, never a model id. Prime's router owns the
mapping; upgrading models touches zero specialist definitions.

## The matrices

All derived live from the specs by `OrganizationRegistry` — they cannot
drift from the source:

| Matrix | Method | Answers |
|---|---|---|
| Plugin | `plugin_matrix()` | which specialists may use each planned plugin (= the Phase 3 plugin requirements spec) |
| Skill | `skill_matrix()` | which specialists require each planned skill (= the Phase 3 skill backlog) |
| Verification | `verification_matrix()` | who owes which gates and evidence kinds |
| Collaboration | `collaboration_matrix()` | who must agree on shared boundaries |
| Escalation | `escalation_matrix()` | department → division → prime → operator, per specialist |
| Activation | `activation_matrix()` | trigger phrase → specialist (collision-free) |

## Self-review — executable, and run at import

The design-review rules are `OrganizationRegistry._validate()`: duplicate
ownership, trigger collisions, dangling references, unplanned
plugins/skills/gates, empty (weak) spec fields, inconsistent budgets, and
task-class coverage all raise `OrganizationIntegrityError` listing every
violation. The catalog cannot load in an inconsistent state.

Boundary rulings made during design (recorded in the catalog docstrings):
flutter-rendering owns in-framework frame efficiency vs android-performance
owning platform-level startup/memory/vitals; static-analysis owns the
automated review surface while judgment review is a CODE_REVIEW step
executed by the owning domain specialist; load-capacity measures service
performance while database-query-optimization fixes DB-level findings;
authentication (who you are) is split from authorization (what you may do).
SUMMARIZATION/CLASSIFICATION task classes are OS-internal utilities and
CONVERSATION is Prime's voice — deliberately not specialist work.

## Phase 3 hand-off

What this blueprint hands to Phase 3, in dependency order: the planned
plugin set (15, specified by the plugin matrix), the planned skill set (35,
specified by the skill matrix), and one implementation per specialist
registered via `ImplementationRegistry.register(id, factory)` — each
receiving its `SpecialistSpec` (budgets, gates, evidence obligations) at
construction. The binding, routing, dormancy, and reporting integration are
already built and tested against stub implementations.
