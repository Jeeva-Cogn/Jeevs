# Hook System

**Package:** `jeevs/hooks/` · **Boot position:** 3rd (registry is
kernel-owned and exists pre-boot; governance attaches its policies here at
boot, before any work is accepted).

## Purpose

Hooks are the OS's synchronous control mechanism: named interception points
around every privileged action, where registered participants can **allow**,
**modify**, or **block** the action before it happens (and observe it after).
Governance enforcement, quality gating at submission, token guards, context
injection, and plugin extensions all attach to the same points — which is
what keeps the OS's entire interception surface auditable in one enum.

## The closed set of hook points

`HookPoint` is deliberately closed — extensions may not invent points,
because an uninventoried interception point is an uninventoried door. The
Phase 1 surface:

| Point | Wraps | Typical registrants |
|---|---|---|
| `PRE_MODEL_CALL` / `POST_MODEL_CALL` | every model invocation | governance, token guard, prompt-injection screening |
| `PRE_TOOL_USE` / `POST_TOOL_USE` | every side effect (file write, shell, network) | governance (the main enforcement point), sandbox plugins |
| `PRE_STEP` / `POST_STEP` | workflow step transitions | governance, metrics timing |
| `PRE_CONTEXT_ASSEMBLY` / `POST_CONTEXT_ASSEMBLY` | context packing | plugins injecting/stripping items, redaction |
| `PRE_MEMORY_WRITE` | every memory write | mandatory secret redaction, retention policy |
| `PRE_SUBMIT` | deliverable handoff to the user | quality gates, final governance check |

## Execution contract

- Hooks at a point run in ascending `priority` (lower = earlier); ties break
  by registration order, so chains are deterministic.
- The first **BLOCK** stops the chain; the action is vetoed with the hook
  owner and reason attached (`ChainOutcome.blocked_by` / `.reason`).
- **MODIFY** replaces the payload for all later hooks *and the action
  itself* — this is how redaction and context injection work.
- **Failure asymmetry** (`FAIL_CLOSED_POINTS`): a raising hook at a
  `PRE_*` action point **blocks** the action (fail closed — enforcement bugs
  over-block, never over-permit); at `POST_*` points the error is logged and
  the chain continues (fail open — observation must never corrupt completed
  work).

## Ownership and detachment

Every registration carries an `owner` (subsystem name or plugin id). This
buys two properties:

- **Attribution** — a blocked action names its blocker; "something denied
  this" is never the answer.
- **Clean unload** — `detach_owner(id)` removes every hook a failed or
  unloaded plugin registered, in one call. `register` also returns a
  per-hook detach callable for finer-grained cleanup.

## Payload conventions

Payloads are plain `dict[str, Any]` by design — hook points wrap actions of
many shapes. Each point's payload schema is owned by the emitting subsystem
and documented there (e.g. `PRE_TOOL_USE` carries `tool`, `arguments`,
`actor`, `risk`, `correlation_id`). Hooks must tolerate unknown keys and
never remove keys they do not own: a MODIFY is a *refinement* of the payload,
not a rewrite.

## Design rules

1. **Hooks are fast.** A hook adds latency to every action at its point;
   anything slow (network calls, model calls) belongs in a workflow step,
   not a hook. Sync hooks must be non-blocking; async hooks are awaited.
2. **Hooks do not emit side effects.** They judge and shape the action; the
   action performs the effect. A hook that writes files is a defect.
3. **Blocks must carry reasons.** `HookResult(BLOCK)` without a reason is a
   review-blocking defect — the reason is what the operator sees on
   escalation and what lands in the audit log.
4. **Governance registers first** (lowest priority values are reserved for
   it), so policy verdicts precede any plugin's opinion.

## Relation to the event system

Every consequential hook outcome is *also* announced as an event afterwards
(e.g. a governance block at `PRE_TOOL_USE` emits
`governance.policy.denied`). Hooks decide; events record. See
[`event-system.md`](event-system.md) for the comparison table.

## Phase roadmap

Phase 1: points, registry, chain semantics, ownership. Phase 2: agents run
inside these same points automatically (they act only through tool/model
paths). Phase 3: per-point latency budgets enforced via metrics alerts.
