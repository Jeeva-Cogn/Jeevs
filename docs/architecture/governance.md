# Governance Architecture

Governance is the answer to the question every autonomous engineering system
must settle first: **who decides, and how is the decision enforced?** In
Jeevs the answer is structural — authority lives in the OS, not in any agent,
and enforcement is the hook system, which every side effect must pass
through. Implementation: `jeevs/governance/` (decisions) and `jeevs/hooks/`
(enforcement).

## The chain of authority

```
User (owner)
  └─ Prime — Executive Engineering Director        [implemented: jeevs/prime]
       · the only interface the user talks to
       · authors workflows, receives escalations, reports outcomes
       · has NO special runtime powers: Prime's actions pass the same
         hooks and policies as any other component — and PrimeConductPolicy
         additionally DENIES Prime itself every implementation verb
  └─ Jeevs OS — this repository
       · PolicyEngine renders allow / deny / escalate for every action
       · hook chain enforces the verdict; pre-action points fail closed
  └─ Specialist agents                              [Phase 3]
       · workloads (StepExecutors), never authorities
```

The deliberate asymmetry: **Prime is an interface to the user's authority,
not a source of authority.** When the OS escalates, it is asking the user
(through Prime); nothing in the OS converts an escalation into an autonomous
decision, and no agent — including Prime — can grant itself permissions.

## Risk model

Every privileged action is described as an `ActionRequest` carrying a dotted
verb (`fs.write`, `tool.shell.exec`, `vcs.push`, `deploy.release`) and a
declared risk level:

| Level | Meaning | Examples |
|---|---|---|
| `LOW` | read-only, workspace-scoped | read files, run analysis |
| `MEDIUM` | reversible writes inside the workspace | edit code, run local tests |
| `HIGH` | hard-to-reverse or outward-facing | git push, deploy, publish, external API writes |
| `CRITICAL` | destructive or security-sensitive | delete data, touch secrets, modify governance config |

Risk is declared by the requesting subsystem and may be **raised, never
lowered**, by policies. The configured `escalation_threshold` (default
`high`) is the baseline policy every installation gets: at or above it, the
action pauses and escalates.

## Decision semantics

`PolicyEngine.decide()` evaluates every registered policy and returns the
strictest verdict — **DENY beats ESCALATE beats ALLOW**:

- **ALLOW** — proceed. The default when no policy objects.
- **DENY** — the action is refused with the deciding policy's reason. Denials
  are terminal for that action; the workflow step surfaces the reason.
- **ESCALATE** — the action and its run are parked (`AWAITING_APPROVAL`);
  the operator sees the action, the actor, the reason, and the evidence, and
  approves or refuses. Approval is scoped to that action instance — it does
  not create a standing permission.

Policies are pure functions of the request (no side effects, no external
calls), so decisions are reproducible and auditable. With
`audit_all_decisions: true` (the default), every decision — including allows
— is emitted as a governance event and lands in the persisted event log.

## Enforcement: why hooks make governance real

A policy engine that components can choose to consult is advice, not
governance. Jeevs closes the gap structurally:

1. Side effects are only reachable through the tool-execution and model-call
   paths, which run inside `PRE_TOOL_USE` / `PRE_MODEL_CALL` hook chains.
2. Governance registers at those pre-action points at boot (before any work
   is accepted — see the boot order in [`runtime.md`](runtime.md)).
3. Pre-action hook chains **fail closed**: a raising policy blocks the
   action. An enforcement bug degrades to over-blocking, never to
   over-permitting.
4. The set of hook points is a closed enum (`HookPoint`); adding one is an
   architecture change. There is no unlisted door.

## Hard rules above all policies

Some rules are not expressible as overridable policy and hold regardless of
configuration:

- Writes outside `governance.workspace_root` are denied.
- Changes to governance configuration itself are `CRITICAL` risk.
- Secrets never enter memory or the event log — the `PRE_MEMORY_WRITE`
  redaction hook is mandatory, not optional.
- Plugin-contributed policies may only tighten (their ALLOW cannot override
  another policy's DENY or ESCALATE — the strictest-verdict rule guarantees
  this by construction).

## Escalation lifecycle

```
step needs action → policy verdict ESCALATE
  → run parked as AWAITING_APPROVAL; governance.policy.escalated emitted
  → operator (via Prime, Phase 2) reviews: action, actor, risk, reason
  → approve: action executes, run resumes at the exact step
  → refuse: step fails with the refusal as its reason; workflow handles it
    like any step failure (retry with a different approach, or fail the run)
```

Escalations are also a *learning* signal: the metrics system counts them
(`governance.escalations.total`), and a recurring, always-approved escalation
is a candidate for a reviewed, committed policy that allows it — moving trust
from repeated human clicks into explicit configuration, where it is diffable
and revocable.

## What Phase 2 added — and what Phase 3 may not change

Phase 2 implemented Prime on this model (see
[`../subsystems/prime.md`](../subsystems/prime.md)): escalations park
directives in `AWAITING_APPROVAL`/`ESCALATED` and resume on the operator's
resolution; Prime cannot resolve its own escalations
(`SelfResolutionError`); and the conduct policy plus a fail-closed
`PRE_TOOL_USE` guard bar Prime from every implementation verb.

Phase 3 adds the specialists. The contract they inherit, verbatim:

- Agents act only as `StepExecutor`s inside governed workflow steps,
  registered with Prime's `SpecialistRegistry` and dormant unless a plan
  needs them.
- Agent identity rides in `ActionRequest.actor`, so policies can be
  actor-aware (e.g. a junior-tier agent's `HIGH` actions always escalate).
- No agent-to-agent channel bypasses the OS: coordination happens through
  workflow state and events, both persisted and auditable.
- Prime's user-facing authority (accepting work, reporting, receiving
  escalations) adds zero runtime privilege.
