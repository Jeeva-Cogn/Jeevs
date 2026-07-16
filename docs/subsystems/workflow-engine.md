# Workflow Engine

**Package:** `jeevs/workflow/` · **Boot position:** 13th — it consumes nearly
every other subsystem.

## Purpose

The workflow is the OS's unit of delivered work: a validated DAG of typed
steps with explicit dependencies, budgets, retries, and quality gates.
Workflows are **data** (`WorkflowSpec`), not code — they can be persisted,
diffed, resumed after a crash, replayed for audit, and (from Phase 2)
authored by Prime directly from a user request. Everything the OS promises
about governance, spend, and quality is enforced *per step*, which is why the
step is the atom of execution.

## The spec model

- **`StepSpec`** — one unit of work: `step_id`, a plain-language
  `description` of what "done" means, a `task_class` (all the router needs),
  `depends_on`, an optional quality `gate`, an optional `token_budget`
  (else the workflow default), `max_retries`, and `optional`.
- **`WorkflowSpec`** — named, described, and validated: `validate()` rejects
  duplicate ids, unknown dependencies, and cycles (Kahn's algorithm). An
  invalid spec never reaches execution — planning errors are caught at
  authoring time.

Note what a step does *not* declare: which model runs it (routing's job),
what context it gets (the context engine's job), or who executes it (the
executor seam). Steps declare intent; the OS supplies the means.

## Execution semantics

- A step becomes runnable when every dependency is `SUCCEEDED`; independent
  branches run concurrently up to `workflow.max_concurrent_steps`.
- Each attempt runs inside `PRE_STEP`/`POST_STEP` hooks, assembles context,
  routes, charges the ledger, and emits `workflow.step.*` events (see the
  full request anatomy in [`../architecture/runtime.md`](../architecture/runtime.md)).
- **Gates:** a step with a `gate` only counts as succeeded when the gate
  passes over the step's verification results. A failed gate fails the
  attempt *with the gate report attached* — quality feedback is input to the
  retry, not a dead end.
- **Retries:** failed attempts retry up to `max_retries` with the failure
  reason (and any gate report) added to the next attempt's context. A step
  that exhausts retries fails the run — unless `optional`, in which case it
  is `SKIPPED` and its dependents treat it as absent.
- **Timeouts:** `workflow.step_timeout_seconds` bounds every attempt; a
  timeout is a failure like any other.

## Step status model

`PENDING → READY → RUNNING → SUCCEEDED | FAILED | SKIPPED | BLOCKED`

`BLOCKED` is the governance state: a policy vetoed or escalated the step's
action. Escalated steps park the run in `AWAITING_APPROVAL`; operator
approval resumes exactly where execution stopped, refusal converts to a
structured failure.

## Crash safety

**Every state transition is persisted before it is acted on** (`RunStore`
protocol: `save`, `load`, `list_active`). A crashed process resumes each
active run from its last recorded state: completed steps stay completed,
the interrupted step re-runs as a fresh attempt. This is why step outputs
live in run state rather than process memory, and why executors must be
idempotent *per attempt* — an attempt may have partially happened.

## The executor seam

`StepExecutor` (protocol) is where "actually doing the work" plugs in:
`execute(run, step) -> output payload`; raising marks the attempt failed
while the engine owns retry and gate logic. **This is the Phase 2 boundary**
— specialist agents are `StepExecutor`s, nothing more. The engine neither
knows nor cares whether a step was executed by a script, a human, or an
agent; the contracts around the step do not change.

## Interactions

| Subsystem | Relationship |
|---|---|
| tokens | opens/closes task+step budgets; exhaustion → structured failure |
| context | assembles each attempt's working set from the step description |
| routing | `task_class` → model, per attempt |
| governance | can block/escalate at `PRE_STEP` and around every action inside |
| verification/quality | claims → evidence → gate, per step |
| events | every transition emitted; metrics and memory consume them |

## Design rules

1. Workflows are data. Code-defined ad hoc sequences bypass persistence,
   audit, and resumability — they are an architecture violation.
2. Step descriptions are written for the executor *and* the audit trail:
   "done" must be checkable, which is what makes gates meaningful.
3. Prefer more, smaller steps: the step is the unit of budget, retry,
   verification, and resume — granularity buys safety.

## Phase roadmap

Phase 1: spec/run models, validation, status semantics, executor and store
protocols. Phase 2: Prime authors specs; agents implement executors.
Phase 3: persistent `RunStore` (SQLite), the scheduler loop, timeout
enforcement, run replay tooling.
