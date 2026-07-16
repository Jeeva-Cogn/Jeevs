# Prime — the Executive Engineering Director

**Package:** `jeevs/prime/` · **Boot position:** 16th (last) — Prime consumes
every subsystem; nothing consumes Prime.

## Purpose

Prime is the only interface between the operator and the engineering
organization. It owns orchestration and owns no implementation: Prime
**plans, delegates, verifies, decides, coordinates, and reports** — every
line of engineering work is performed by specialist `StepExecutor`s running
inside governed workflow steps. Prime is not another assistant bolted onto
the OS; it is the OS's directive pipeline given an accountable owner.

## What Prime can never do (and what enforces it)

| Prohibition | Enforcement |
|---|---|
| Write production code / execute specialist work | `PrimeConductPolicy` DENIES any `ActionRequest` with `actor="prime"` on implementation verbs (`tool.*`, `fs.*`, `vcs.*`, `deploy.*`, `db.*`); `prime_tool_guard` BLOCKS at the fail-closed `PRE_TOOL_USE` hook. Prime also has no executor: work reaches side effects only through the specialist registry. |
| Review its own decisions | `EscalationCoordinator.resolve()` raises `SelfResolutionError` for any resolver identifying as Prime. |
| Bypass governance | Prime acts through the same policy engine and hook chains as everything else; the conduct rules are installed at `start()`, before any objective is accepted. |
| Invent requirements / APIs / libraries | The `StructuredAdvisor` plans strictly from declared work items and success criteria; anything missing becomes a clarification question (`NEEDS_CLARIFICATION`), never a guess. |
| Ignore verification failures | An unaccepted verification result fails the attempt (`unverified claims: …`); unmet success criteria fail the directive even when every step succeeded. |
| Expand scope without approval | Plans exceeding the token ceiling, containing steps at/above the governance risk threshold, or exceeding the task/session budget park in `AWAITING_APPROVAL` until the operator settles a `PLAN_APPROVAL` escalation. |
| Override quality gates | `quality.override.*` is on the prohibited-action list; gate failures feed retries or fail the run. |

## Component map

The seventeen Phase 2 build items and where each lives:

| Component | Module |
|---|---|
| Architecture | this document + module docstrings |
| Runtime | `runtime.py` — `Prime` (the Subsystem), `PrimeServices` (explicit dependency bundle) |
| Lifecycle | `runtime.py` — `start`/`stop`/`health` + the directive pipeline `handle()` |
| State machine | `state.py` — `DirectivePhase`, closed `TRANSITIONS` graph, `Directive` with append-only history |
| Decision engine | `decision.py` — Type 1/2 classification, tie-breaker ladder, `PrimeDecision` records |
| Planning engine / execution planner | `planning.py` — DAG build + validation, gate resolution, estimates, approval verdict |
| Orchestration engine / workflow coordinator | `orchestration.py` — wave scheduler, attempt discipline, retry/early-stop semantics |
| Verification coordinator | `assurance.py` — claims → evidence, acceptance policy, criteria checking |
| Quality coordinator | `assurance.py` — gate resolution/evaluation, failure summaries |
| Routing coordinator | `coordinators.py` — per-attempt selection, fallback skipping, events |
| Escalation coordinator | `escalation.py` — raise/wait/resolve, self-resolution bar |
| Context coordinator | `coordinators.py` — envelopes, per-step assembly, `DirectivePinsSource` |
| Memory coordinator | `coordinators.py` — episodic outcomes in (via `PRE_MEMORY_WRITE`), recall out |
| Token coordinator | `coordinators.py` — directive budgets, charges, threshold events, extensions |
| Reporting system | `reporting.py` — `EngineeringReport` from recorded state, markdown rendering |
| Intent model | `intent.py` — `Objective`, `WorkItem`, complexity tiers, conservative kind inference |
| Advisor seam | `advisor.py` — the one place model-backed judgment attaches |

## The directive pipeline

```
Objective
  → RECEIVED            directive created; correlation id = directive id
  → ASSESSING           advisor: intent kind, complexity, clarifications
  → NEEDS_CLARIFICATION questions reported; directive closes CANCELLED
  → PLANNING            draft → validated DAG, gates resolved, estimates
  → AWAITING_APPROVAL   only if: risky steps ≥ threshold, spend > ceiling,
                        or budget exceeded — PLAN_APPROVAL escalation
  → EXECUTING           budget opened (estimate × safety factor); pins
                        registered; orchestration in waves:
                          per attempt: policy verdict → PRE_STEP hooks
                          → context assembly → routing → specialist
                          → charge actuals → verify claims → gate
                          (ESCALATED ⇄ EXECUTING around governance pauses)
  → VERIFYING           every success criterion re-verified against evidence
  → REPORTING           EngineeringReport built from recorded state only
  → COMPLETED | FAILED | CANCELLED
```

Load-bearing semantics, each covered by a test in `tests/prime/`:

- **Retry only the failed step.** A failed attempt returns its step to
  PENDING with the failure (and gate findings) injected into the next
  attempt's context; completed steps never re-run.
- **Early stop, honestly.** Once criteria are verified, *unstarted* steps
  are skipped — but a step that already attempted still owes a terminal
  state. A failed gate can never be washed out by early stop (the test
  suite caught exactly this interaction; the rule is now structural).
- **Escalation is a pause.** Governance ESCALATE parks the directive
  (`ESCALATED`), resumes at the exact step on approval, and converts a
  refusal into an honest `BLOCKED` failure with the operator's reason.
- **Budgets are consent.** The directive budget is the safe estimate
  (capped at the task budget unless the operator approved more); a retry
  that cannot afford its estimate raises a `BUDGET_EXTENSION` escalation
  rather than silently spending.
- **Every conclusion reports.** All paths — success, failure, refusal,
  clarification — pass through REPORTING; the report is built from the
  directive record, the run, the ledger, and verification results, never
  from narration.

## The advisor seam

Prime's only judgment-shaped operations — understanding an objective and
drafting its decomposition — flow through the `Advisor` protocol. Phase 2
ships `StructuredAdvisor`: deterministic, accepts fully declared objectives,
returns specific clarification questions otherwise, and validates (never
edits) the declared decomposition. This is the "no assumptions" rule as
executable behavior. The model-backed advisor (a routed
`CONVERSATION`/`DEEP_REASONING` call) attaches behind this same protocol
when the provider client lands in Phase 3 — no engine changes.

## Specialists (the Phase 3 boundary)

`SpecialistRegistry` holds named executor factories with declared task-class
coverage. Registration is cheap and dormant; activation happens per
directive and only for the classes the plan needs (`prime.specialist.
activated` events name exactly who woke), and everyone returns to dormancy
when the run ends. A plan needing an uncovered class fails at readiness,
naming the gap. Specialist agents are *not* part of Phase 2 — the tests
exercise the seam with scripted stubs, which is the point: the contract is
proven before the organization exists.

## Integration summary

kernel (16th managed subsystem; boots under `Kernel` — tested) · config
(`prime` section) · events (`prime.*` names, `DIRECTIVE` category, directive
id as correlation id) · hooks (`PRE_TOOL_USE` guard, `PRE_STEP`/`POST_STEP`,
`PRE_MEMORY_WRITE`) · governance (conduct policy + per-step verdicts) ·
tokens (directive budgets, threshold/exhaustion events, per-model spend) ·
context (pins source + envelopes) · memory (episodic outcomes, planning
recall) · routing (per-attempt, failed-model skipping) · workflow
(spec/run/store contracts; `InMemoryRunStore` reference) · verification
(claims + criteria) · quality (gates per step) · metrics (runs, failures,
durations, retries, escalations, denials, spend) · knowledge (attaches as a
context source via `PrimeServices.extra_context_sources` when the Phase 3
index lands).

## Phase roadmap

Phase 2 (this change): everything above, with 45 unit/integration tests.
Phase 3: specialist executors, the model-backed advisor, persistent
stores, and the provider client — all behind seams Prime already uses.
