# Jeevs OS — Architecture Overview

Jeevs is an operating system for AI software engineering. Like a classical OS,
it does not do the domain work itself: it schedules work, allocates resources,
enforces authority, and provides the services every workload needs. The
workloads here are engineering tasks — building websites, Android and Flutter
apps, Python/FastAPI backends, AI integrations — and, from Phase 2 onward, the
processes running those workloads are specialist agents coordinated by Prime.

This document explains the design in terms of the four questions any operating
system must answer.

## 1. Who is allowed to do what? — the authority plane

Two subsystems form the authority plane:

- The **hook system** (`jeevs.hooks`) defines the closed set of interception
  points around every privileged action: model calls, tool executions,
  workflow steps, context assembly, memory writes, and deliverable
  submission. Side effects are only reachable through these points.
- The **governance engine** (`jeevs.governance`) attaches policies at those
  points and returns one of three verdicts for each action: **allow**,
  **deny**, or **escalate** to the human operator. Risk is graded (LOW →
  CRITICAL) and the escalation threshold is configuration, not code.

The consequence: no future agent needs to be individually trusted. An agent is
just a `StepExecutor`; everything it attempts flows through the same hooks and
the same policies as core code. Pre-action hooks fail *closed* — an erroring
policy blocks the action rather than waving it through.

See [`governance.md`](governance.md) for the full authority model.

## 2. What does a workload get to see and spend? — the resource plane

Three engines manage the two scarce resources, attention and tokens:

- The **token engine** (`jeevs.tokens`) gives every scope of work (session →
  task → step) an explicit budget and records every model call in a ledger.
  Crossing the warn threshold emits an event; crossing the compaction
  threshold triggers context compaction; the hard limit stops work.
- The **context engine** (`jeevs.context`) assembles the working set for each
  model call from registered sources, packing by tier (pinned → priority →
  standard → opportunistic) and relevance within the granted token envelope.
  Irrelevant context is dropped even when space remains.
- The **model routing system** (`jeevs.routing`) maps the *kind* of thinking a
  step declares (deep reasoning, code generation, review, summarization,
  classification, conversation) to a concrete model, checking window and
  budget constraints and walking a fallback chain on runtime failure.

Together they make cost and attention first-class: every token is attributed,
every context item has provenance, and model choice is a routing table — not
a hard-coded string in workflow code.

## 3. How does work actually happen? — the execution plane

- The **workflow engine** (`jeevs.workflow`) is the unit of delivered work: a
  validated DAG of typed steps with dependencies, budgets, retries, and
  gates. Workflows are data, so they can be stored, resumed after a crash,
  replayed, and — in Phase 2 — authored by Prime from a user request.
- The **event system** (`jeevs.events`) is the nervous system: every state
  change is announced as an immutable, correlation-tagged event. Events
  report the past and cannot veto anything (that is the hooks' job);
  metrics, audit, and memory all feed off the same stream.
- The **kernel** (`jeevs.kernel`) sequences it all: fail-fast boot in a
  canonical dependency order, health reporting, reverse-order shutdown.

See [`runtime.md`](runtime.md) for boot order and the anatomy of a request.

## 4. How does the OS get better over time? — the learning plane

Four subsystems close the loop between doing work and doing it better:

- The **memory engine** (`jeevs.memory`) records what happened (episodic),
  distills what is true (semantic), and accumulates what works (procedural).
  Consolidation periodically reviews episodic records and promotes patterns.
- The **knowledge system** (`jeevs.knowledge`) holds what the OS was *given*
  rather than what it learned: curated, domain-tagged reference material for
  the target stacks, indexed into token-bounded chunks.
- The **skill system** (`jeevs.skills`) versions proven procedures. Skills
  are the promotion target of procedural memory and carry live success
  statistics.
- The **metrics system** (`jeevs.metrics`) quantifies all of it — throughput,
  failure rates, token economics, gate failures, escalation counts — under
  canonical names.

## The quality boundary

Nothing leaves the OS on the model's word alone:

- The **verification system** (`jeevs.verification`) turns claims ("tests
  pass", "the endpoint responds") into evidence-backed facts by actually
  running commands, probing endpoints, and capturing artifacts. A check that
  cannot run reports *inconclusive*, never *passed*.
- The **quality system** (`jeevs.quality`) applies judgment over those facts
  at named gates, attached to workflow steps and to the `PRE_SUBMIT` hook.
  Findings at or above the configured severity block the deliverable and
  return it to the producing step with an actionable report.

## Extension without erosion

The **plugin system** (`jeevs.plugins`) and skill system extend the OS without
weakening it. A plugin's manifest declares exactly which capabilities it uses
(hooks, event access, context sources, policies, routing profiles, tools,
knowledge, metrics) and the runtime exposes only those; governance policies
contributed by plugins may tighten decisions but never loosen them. The
**configuration system** (`jeevs.config`) keeps every tunable in one typed,
validated tree — a bare checkout boots on defaults, and a typo is a boot
error, not silent misbehavior.

## Design invariants

These hold across all phases and are the tests any future change must pass:

1. **No side effect without a hook point.** If an action cannot be
   intercepted, it does not ship.
2. **No spend without a ledger entry.** Every model call charges a budget.
3. **No claim without evidence.** Verification precedes acceptance.
4. **Events are facts; hooks are control.** Never conflate the two.
5. **Agents are workloads, not authorities.** Contracts live in the OS.
6. **Extensions declare intent.** Undeclared capability is a validation
   failure, not a discovery at runtime.
7. **Fail fast at the boundary.** Boot errors beat runtime surprises;
   pre-action hooks fail closed.
