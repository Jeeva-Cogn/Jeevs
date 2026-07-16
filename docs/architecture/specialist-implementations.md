# Specialist Implementations

**Package:** `jeevs/agents/` (the reserved directory, now real) · **Seam:**
the organization's `ImplementationRegistry`, used exactly as designed —
no OS, Prime, organization, or skill contract changed.

## Design: one lifecycle, thirty-five behaviors

Every rule Phase 3B imposes on *all* specialists lives once, in
`SpecialistExecutor` (`base.py`); what distinguishes each specialist lives
in its `Procedure`. Duplicated lifecycle logic is structurally impossible,
and no procedure is generic — each declares its own capabilities,
artifacts, and claims.

```mermaid
flowchart LR
    P[Prime step] --> D[Org dispatcher] --> E[SpecialistExecutor]
    E --> V1[validate: work order, spec/procedure match,<br/>skills composed, capabilities provided, budgets > 0]
    V1 --> PR[Procedure.run]
    PR --> SK[method = skill composition sections<br/>bounded by context budget]
    PR --> CG[cognition — metered by reasoning tier<br/>minimal 1 / standard 2 / deep 4 calls]
    PR --> CAP[capabilities — permissioned by spec.plugins,<br/>every run becomes evidence]
    PR --> F[finalize: every claim evidenced,<br/>kinds ⊆ spec.evidence, structured output]
```

## Constructor injection (nothing hard-coded)

Each executor receives: its **organization spec** (ownership, budgets,
gates, evidence kinds, allowed plugins), its **skill composition** (the
validated transitive closure from the library), the **capability kit** (the
15 plugin *interfaces* from `capabilities.py` — no direct GitHub/Docker/
DB/filesystem access exists in this package), the **cognition provider**
(the model seam, scripted in tests, plugin-supplied later), and its
**procedure**. `build_implementations` validates the whole assembly first
— exact procedure↔specialist coverage, composable skills, provided
capabilities — reporting every problem at once, then registers all 35
factories with the existing `ImplementationRegistry`.

## The rules, as mechanisms

| Rule | Mechanism |
|---|---|
| No planning / orchestration / peer activation | `WorkContext` is the procedure's entire world: no run, no registry, no Prime surface is reachable |
| Never bypass governance | capabilities come from the kit; Phase 3C's runtime wraps every call in the governed hook path |
| Never bypass verification | `claim_run` fails the attempt on a failed tool run — failure is never absorbed into a claim |
| Never bypass quality gates | gates ride the spec into `verification` metadata; Prime evaluates them as before |
| Respect budgets / stop after success | token metering raises `BudgetViolation` past `spec.token_budget`; cognition calls capped by reasoning tier; the procedure's return ends the attempt with remaining budget reported unspent |
| Consume skills, never duplicate knowledge | `work.method()` assembles the skill composition's sections (context-budget-bounded); procedures contain zero engineering guidance |
| Evidence discipline | finalization rejects claims without evidence, evidence kinds outside the spec, and work with no claims at all |

## Output contract

Every execution returns: `result` (artifacts), `claims`, `evidence`
(the bundle: claim → kind/summary/reference), `verification` (required
checks, gates, kinds used), `usage` (token accounting Prime charges),
`metrics` (duration, cognition/capability calls, budget remaining),
`skills_consumed`, and `summary`. Deterministic given the same injected
seams — the test suite executes all 35 against scripted fakes and asserts
the contract per specialist.

## Evidence conformance

Tool runs carry their native evidence kind; when a specialist's spec
declares a narrower set, `evidence_for` captures the run output as a FILE
evidence artifact (the verification design's artifact rule) — and fails
loudly when no conformance exists, so spec/procedure mismatches surface in
tests, not production.

## Testing

48 tests: all 35 specialists smoke-executed against the full output
contract (including permission discipline — only allowed plugins touched —
and skill consumption); failure tests (empty work order, failed
verification runs, unevidenced claims, capability overreach); budget tests
(token ceiling, reasoning allowance); context tests (method bounded, no
conversation history); construction/assembly validation; and two
end-to-end directives through Prime with real executors at the seam —
including the honest-failure path and dependency-output flow.
