# Runtime Architecture

How a Jeevs OS process starts, serves work, and stops. The implementation
lives in `jeevs/kernel/`; this document explains the sequencing decisions.

## The kernel is thin by design

`jeevs.kernel.Kernel` owns exactly four things: the validated configuration,
the event bus, the hook registry, and the subsystem registry. It contains no
domain logic — it cannot route a model call or judge a deliverable. Anything
the kernel *could* do would be un-interceptable (hooks run inside subsystems,
not around the kernel), so keeping the kernel thin is a governance property,
not just a style preference.

The bus and the hook registry are created by the kernel *before* any
subsystem starts because they are the two shared communication fabrics —
every subsystem receives references to both at construction time.

## Boot

Boot order is declared once, in `jeevs.SUBSYSTEM_BOOT_ORDER`, and enforced by
the registry: a subsystem may only depend on subsystems that boot before it.

```
config → events → hooks → metrics → governance → tokens → memory
→ knowledge → context → routing → skills → plugins → workflow
→ verification → quality
```

The reasoning behind the ordering:

1. **config** first — everything else is constructed from its section.
2. **events, hooks** next — the communication fabrics (kernel-owned, but
   their subsystem wrappers start here and attach persistence).
3. **metrics** early — so every later subsystem's startup is measurable.
4. **governance** before anything that can act — policies must be attached
   to hook points before the first privileged action is possible.
5. **tokens** before **memory/knowledge/context** — assembly needs budgets.
6. **context** after its sources (memory, knowledge) exist to register.
7. **routing** after tokens/context — routing decisions read both.
8. **skills** before **plugins** — plugins may reference skills; then
   **workflow**, which consumes everything above.
9. **verification, quality** last — they judge output and depend on the
   full execution stack being present.

Boot is **fail-fast and atomic**: if any subsystem's `start()` raises, the
kernel emits `kernel.subsystem.failed`, stops the already-started subsystems
in reverse order, and re-raises. A partially booted OS never accepts work —
accepting work with, say, governance up but verification down would silently
lower the quality bar.

At boot the kernel also creates the runtime state tree
(`.jeevs/{memory,events,metrics,logs}`) so no subsystem ever handles a
missing-directory case mid-request.

## Anatomy of a request

Once Phase 2 adds Prime, a user request travels this path. Every arrow below
is already a Phase 1 contract:

```
user request
  → correlation_id assigned at ingress
  → WorkflowSpec authored (Phase 2: by Prime) and .validate()d
  → WorkflowRun created; budgets opened on the TokenLedger (task scope)
  → for each runnable step (dependencies SUCCEEDED):
      PRE_STEP hooks               (governance can block/escalate here)
      ContextAssembler.assemble()  (inside PRE/POST_CONTEXT_ASSEMBLY hooks,
                                    within the envelope tokens grants)
      ModelRouter.route()          (task class + window + budget → model)
      PRE_MODEL_CALL hooks → model call → POST_MODEL_CALL hooks
      tool use, if any:            PRE_TOOL_USE → effect → POST_TOOL_USE
      TokenLedger.charge()         (estimate before, reconcile after)
      claims → VerifierRegistry    (evidence captured to .jeevs/logs)
      StepSpec.gate → QualityGate.evaluate()  (blocking findings → retry
                                               or FAILED with the report)
      POST_STEP hooks; workflow.step.* events; state persisted (RunStore)
  → PRE_SUBMIT hooks on the final deliverable (quality attaches here too)
  → episodic memory written (PRE_MEMORY_WRITE hooks: redaction/retention)
  → budgets closed; final spend to metrics
```

Three properties of this path are load-bearing:

- **Interception is structural.** There is no branch from "model produced
  output" to "side effect happened" that skips a hook point.
- **State precedes action.** The workflow engine persists every transition
  before acting on it, so a crash resumes from the last recorded state
  (`RunStore` contract) instead of re-running completed steps.
- **Escalation is a pause, not a failure.** A governance ESCALATE verdict
  parks the run in `AWAITING_APPROVAL`; operator approval resumes it exactly
  where it stopped.

## Concurrency model

The OS is asyncio-native and single-process in Phase 1. Concurrency exists at
the step level: independent DAG branches run concurrently up to
`workflow.max_concurrent_steps`. The bus delivers one event's subscribers
sequentially (deterministic per event) while distinct events interleave.
Blocking work (subprocess-based verifiers, file IO) belongs in executors, not
on the loop. The single-process assumption is confined to the reference
implementations (in-process bus, in-memory ledger); the contracts are
transport-agnostic, which is what makes a multi-process Phase 3+ possible
without breaking callers.

## Health and degradation

Every subsystem reports `HEALTHY`, `DEGRADED`, or `UNHEALTHY` on demand
(`SubsystemRegistry.health_snapshot()`). `DEGRADED` keeps the OS running with
impaired service (e.g. knowledge index rebuilding); `UNHEALTHY` in any
subsystem marks the OS degraded and blocks *new* work while in-flight runs
finish or park. Health rolls up into the future FastAPI control plane's
`/health` endpoint; the snapshot shape is already fixed by Phase 1.

## Shutdown

Shutdown runs the boot sequence in reverse, so dependents stop before their
dependencies (workflow drains before tokens closes its ledger; everything
stops before events flushes its log). `stop()` must be idempotent and
tolerate partial startup, because the same path runs after a failed boot.
Errors during shutdown are logged and never mask the original failure.
