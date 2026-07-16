# Token Management Engine

**Package:** `jeevs/tokens/` · **Boot position:** 6th — before every
subsystem that spends (context, routing, workflow).

## Purpose

Tokens are the OS's unit of spend — they are simultaneously money (API
cost), attention (context window), and time (generation latency). The token
engine makes spend **explicit, attributed, and bounded**: every scope of
work has a budget, every model call charges a ledger, and thresholds fire
early enough for the system to adapt instead of hitting a wall.

## Budget scopes

Budgets nest: **SESSION** (one user working session, default 2M tokens)
contains **TASK** (one delegated unit, default 400K) contains **STEP** (one
workflow step, from `StepSpec.token_budget` or the workflow default). A
charge is recorded at the step and rolls up; exhaustion at any level stops
work at that level — a runaway step cannot silently drain its sibling steps'
budgets, and a runaway task cannot drain the session.

## The ledger

`TokenLedger` is the authoritative record:

- `open_budget` / `close_budget` bracket a scope's lifetime (the token
  subsystem wires these to `workflow.run.*` events); closing returns the
  final budget for metrics and episodic memory.
- `charge` records a `Charge` (scope, model, input/output tokens, purpose)
  and **enforces the hard limit**: a charge that would exceed the limit
  raises `BudgetExceededError` and the model call must not be made.
- Charging is **estimate-then-reconcile**: the router's cost estimate is
  charged *before* the call (so the limit check is meaningful), then a delta
  charge trues it up with the provider's actual usage after. The invariant —
  no call without a prior ledger entry — is one of the OS's design
  invariants.
- `spend_by_model()` aggregates for routing-efficiency review: it is how the
  installation learns that, say, summarization traffic on an expensive model
  is money misrouted.

## Thresholds — the early-warning ladder

Each budget carries two fractions (configurable):

| Threshold | Default | Effect when crossed |
|---|---|---|
| `warn_fraction` | 0.75 | `tokens.budget.threshold` emitted; routing begins preferring cheaper models where the task class allows a downshift |
| `compact_fraction` | 0.85 | `tokens.compaction.triggered` emitted; the context engine tightens packing and summarizes long-lived context |
| hard limit | 1.0 | `BudgetExceededError`; the step stops. `tokens.budget.exhausted` emitted; the workflow engine fails or parks the step, and the operator decides whether to extend |

`ChargeOutcome` reports *crossings* (not levels), so each threshold fires
exactly once per budget — subscribers see edges, not noise.

## What exhaustion means

Running out of budget is a **planning signal, never an emergency to be
worked around**. The workflow engine treats exhaustion like any structured
failure: the step fails with the ledger's reason, and the resolution paths
are (a) the operator extends the budget knowingly, (b) the work is re-planned
into smaller steps, or (c) the task is judged not worth the spend. What the
OS never does is silently degrade output quality to squeeze under a limit.

## Interactions

- **Context engine** — asks the ledger for the remaining envelope before
  packing; reacts to compaction events.
- **Model routing** — rejects candidates the remaining budget cannot afford
  (`RoutingRequest.remaining_budget`); downshifts cost tiers after warn.
- **Workflow engine** — opens/closes task and step budgets around run
  lifecycle; converts `BudgetExceededError` into structured step failure.
- **Metrics** — `tokens.spent.total` (by model), `tokens.budget_utilization
  .ratio`, `tokens.compactions.total`.
- **Memory** — final per-task spend lands in episodic records, so future
  planning (Phase 2 Prime) can estimate from history instead of guessing.

## Design rules

1. No model call without a prior charge. No exceptions, including OS-internal
   calls (consolidation, summarization) — those charge a system session.
2. Budgets are set by the *requester* of work (user → session, planner →
   task), never by the component doing the spending.
3. Prices are not hard-coded: the ledger counts tokens; cost-in-currency is
   a metrics-layer multiplication using externally maintained rates.

## Phase roadmap

Phase 1: scopes, ledger, thresholds, exhaustion semantics. Phase 2: Prime
sets task budgets from remembered actuals. Phase 3: persistent ledger under
`.jeevs/`, currency reporting, per-model rate tables.
