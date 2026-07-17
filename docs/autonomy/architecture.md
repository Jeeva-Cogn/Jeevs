# Autonomy Layer Architecture (Phase 5)

Phase 5 turns Jeevs from a platform into an **autonomous engineering
operating system**: it can plan, execute, monitor, recover, learn, and
coordinate multi-step work. It does so by **composing** the frozen Phase 1–4
contracts — not by reimplementing them. Everything here lives under
`jeevs/autonomy/`; no frozen package is modified, and the whole operating
system, Prime, organization, skills, agents, intelligence, plugin runtime,
persistence, providers, and control plane are byte-identical after this
phase.

## The reuse principle

A great deal of what "autonomy" needs already exists. The autonomy layer's
first job is to *use* it:

| Autonomy capability | Reuses (frozen / prior phase) |
|---|---|
| Durable event log, replay | `jeevs.events.EventBus`, the persistence KV layer |
| Telemetry, tracing | `jeevs.metrics.MetricsRegistry` |
| Tiered memory | `jeevs.memory.MemoryStore`, `jeevs.workflow.RunStore` |
| Task graph, execution state | `jeevs.workflow` (`WorkflowSpec`/`WorkflowRun`/`StepStatus`) |
| Cost tiers, task classes | `jeevs.routing` (`DEFAULT_PROFILES`, `TaskClass`) |
| Decomposition (model-backed) | the frozen cognition seam (`jeevs.agents.CognitionProvider`) |
| Plugin metadata, capabilities | `jeevs.plugins.PluginManifest`, the closed `Capability` set |
| Learning inputs | `jeevs.intelligence` observations, plugin health |

The autonomy modules add only the genuinely missing pieces: a goal→plan
planner, a cancel/rollback/priority orchestrator, a durable event log, a
tracing/timeline telemetry layer, a tiered memory *manager*, a *declarative*
workflow authoring layer, plugin *signatures* and package trust, and an
advisory *learning* recommender.

## The modules

```mermaid
flowchart TD
    GOAL[Goal or workflow definition] --> PLAN[planner.GoalPlanner]
    WF[workflows.WorkflowDefinition<br/>YAML / JSON / Python] -->|compile| PLAN
    PLAN -->|AutonomousPlan → WorkflowSpec| ORCH[orchestrator.AutonomousOrchestrator]
    ORCH -->|drives| RUN[(frozen WorkflowRun / RunStore)]
    ORCH -->|events| BUS[frozen EventBus]
    ORCH -->|spans, metrics| TEL[telemetry.TelemetryCollector]
    BUS --> LOG[(events.EventLog — durable, replayable)]
    ORCH -->|outcomes| LEARN[learning.LearningEngine — advisory]
    MEM[memory.MemoryManager] -.-> RUN
    RUNTIME[runtime.AutonomyRuntime] --> PLAN
    RUNTIME --> ORCH
    RUNTIME --> LOG
    RUNTIME --> TEL
    RUNTIME --> LEARN
    MARKET[marketplace.Marketplace<br/>packages · Ed25519 · resolution] -.gates.-> PLUGINS[frozen plugin runtime]
```

### 5A — Planner (`planner.py`)

`GoalPlanner` turns a goal into an `AutonomousPlan`: a task graph with
dependencies, parallel-batch identification (topological layers), and
projected cost/time/risk plus a generated `RetryStrategy` per task. It
compiles to the frozen `WorkflowSpec` (`to_workflow_spec()`), so the plan is
executable by the workflow engine and the orchestrator.

**Honesty:** decomposition is never fabricated. It comes from caller
structure (`StructuredDecomposer`) or a real model through the frozen
cognition seam (`ModelDecomposer`, which parses strict JSON and raises on
unusable output). Estimates are labelled projections from routing cost tiers
and task-class duration heuristics — not measurements. `replan()` drops
completed tasks, prunes satisfied dependencies, and marks work blocked by
failures, without inventing new tasks.

### 5B — Orchestrator (`orchestrator.py`)

`AutonomousOrchestrator` drives a plan over the frozen
`WorkflowRun`/`StepStatus`/`RunStore`, adding what long-running autonomous
work needs and Prime's directive path does not expose: bounded parallel
workers, **cancellation**, **pause/resume**, **saga rollback**
(reverse-order compensation), per-task **timeouts**, **retry** policies,
**resource budgeting**, and **priority** scheduling. State is durable and
recoverable (it *is* a `WorkflowRun`). A task is executed by an injected
`TaskRunner`; nothing is faked — if a task cannot run, the run fails with
that reason.

This is distinct from Prime's `OrchestrationEngine`, which binds the
governed directive pipeline (routing, verification, quality gates,
escalations). The autonomous orchestrator is the general lower-level
execution primitive.

### 5C — Memory (`memory.py`)

`MemoryManager` organises the frozen `MemoryStore` into cognitive tiers —
short-term (conversation/task, episodic), working (the authoritative
`WorkflowRun` from the run store, *not copied*), long-term
(project/knowledge/preferences, semantic with supersession versioning) — and
adds extractive summarisation and retention expiry over the store's existing
`recall`/`forget`. No new storage; summaries never invent narrative.

### 5D — Events (`events.py`)

`AutonomyEvents` names the layer's events as strings on the frozen bus
(reusing `EventCategory`; `CoreEvents` is untouched, `PluginLoaded` reused
verbatim). `EventLog` persists every event to the KV layer with a
restart-surviving monotonic sequence and replays by name pattern, category,
correlation id, or time. A storage failure never fails the producer.

### 5E — Telemetry (`telemetry.py`)

`TelemetryCollector` records latency, tokens, cost, retries, failures, cache
hit rate, and task/run durations into the frozen `MetricsRegistry`; `Tracer`
adds spans and an execution timeline (span durations flow into the same
registry); `structured_logger` emits JSON logs. It feeds and reads the one
registry — it does not duplicate it.

### 5F — Workflows (`workflows.py`)

The declarative authoring layer: `WorkflowDefinition` in YAML, JSON, or
Python (`WorkflowBuilder`), with variables, conditions (`when`), loops
(`for_each`), branching, retries, approvals (human checkpoints), and an
(informational) schedule. `compile_workflow` expands it into an
`AutonomousPlan`. **Conditions are evaluated by a restricted AST evaluator
(`safe_eval`) that permits only literals, variable references, comparisons,
boolean logic, membership, and arithmetic — never calls, attributes, or
imports.** A declarative workflow cannot run code. Scheduling is *carried*,
not run — triggering is delegated to the platform scheduler.

### 5G — Marketplace (`marketplace.py`)

The third-party plugin package foundation over the frozen `PluginManifest`:
a package format (`plugin.yaml` + `marketplace.yaml`), semver comparison and
constraint resolution with topological order, capability permissions against
the frozen closed set plus a deployment allow-list, **real Ed25519
signatures** via the `cryptography` library (SEC-7: never hand-rolled),
compatibility validation, and a `LoadDecision` that gates on every check.
The foundation gates; it does not execute untrusted plugin code — sandboxed
execution is a separate concern and is not faked.

### 5H — Learning (`learning.py`)

`LearningEngine` records execution outcomes and computes provider success
rates, routing quality, prompt effectiveness, and retry effectiveness, then
emits **advisory** routing/planning/prompt recommendations with evidence and
a sample-size confidence. It **never trains a model** and **nothing is
applied automatically**; below the confidence threshold it says
"insufficient data" rather than guessing. It ingests the intelligence
layer's `StepObservation`s so it builds on existing data.

## The composition root

`AutonomyRuntime` (`runtime.py`) wires the modules into one autonomous
execution loop — the way `JeevsPlatform` is the composition root for the
Phase 4 control plane. It owns the durable event log, telemetry, the
learning engine, and an optional memory manager, and offers `run_goal`,
`run_plan`, and `run_workflow`, recording every task outcome into learning
and streaming events to the durable log. It composes only public seams; a
runtime with no KV or memory store still runs, and a goal with no
decomposer/model cannot be planned (explicit error) rather than faked.

## Validation

`tests/autonomy/` covers each module plus cross-module integration and edge
cases: durable capture/replay/restart, telemetry and tracing, tiered memory,
planning and replanning, parallel execution with cancel/pause/resume/
rollback/timeout/budget/priority, declarative workflows (loops, branches,
approvals, safe evaluation), Ed25519 signatures and dependency resolution,
advisory learning, and the runtime end to end. The autonomy package is
mypy-clean; the frozen surface is byte-identical.
