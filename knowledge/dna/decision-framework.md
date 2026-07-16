---
domain: software-engineering
authority: 1.0
---

# Decision Framework

How engineering decisions get made, by whom, and with what record. The
framework has one job: match decision *cost* to decision *ceremony* — big
ceremony for one-way doors, near-zero ceremony for reversible choices — so
that speed and safety stop competing.

## Step 1 — Classify the decision

| Class | Test | Ceremony |
|---|---|---|
| **Type 1 — one-way door** | Undoing costs more than deciding carefully now: public API shapes, storage engines, core frameworks, published names, anything users build against | Full record (ADR) *before* acting; operator approval |
| **Type 2 — reversible** | A wrong choice is corrected by a normal change: internal structure, library picks with thin usage, naming inside a module | Decide now, note in the PR, move on |
| **Type 2 → 1 drift** | A Type 2 choice that accretes dependents becomes Type 1 in place | Re-classify at the second dependent; record then |

Most decisions are Type 2 and the framework's main instruction is: **stop
deliberating and decide** — reversible decisions delayed are pure cost. The
framework's second instruction: **never let a Type 1 sneak through at Type 2
ceremony** because it arrived disguised as a small change.

## Step 2 — Map to governance risk

Decision class and action risk are related but distinct — classification
sets the *ceremony*, the OS risk model sets the *authorization*
(`docs/architecture/governance.md`): LOW/MEDIUM actions proceed
autonomously; HIGH and CRITICAL escalate regardless of how reversible the
underlying decision is. A reversible decision executed by an irreversible
action (e.g. "try this schema" via a production migration) takes the
action's risk, not the decision's class.

## Step 3 — For Type 1: the decision record (ADR)

One markdown file per decision, in the affected repository under
`docs/decisions/`, numbered sequentially (`0007-storage-engine.md`):

```markdown
# 0007 — <decision, stated as a choice made>
Status: proposed | accepted | superseded by 00NN
Date, deciders

## Context        — the forces, constraints, and the deadline reality
## Options        — 2–4 real options, each with its honest costs
                    (an ADR with one option is a memo, not a decision)
## Decision       — the choice, and the primary reason in one sentence
## Consequences   — what gets harder, what we're betting on, the exit cost
                    we accepted, and the trigger that would reopen this
```

Rules: written *before* implementation for Type 1; superseded, never
edited (Article XI — the trail appends); cited by number in code comments
where the decision's residue lives ("see ADR-0007").

## Step 4 — Tie-breakers

When options genuinely balance, decide by standing priority order instead of
re-arguing values each time:

1. **Correctness** over everything.
2. **Security** over convenience.
3. **Simplicity** over performance — until a measurement objects.
4. **Reversibility** over marginal advantage.
5. **Boring** over novel at equal fitness.
6. **The user's stated preference** over house taste.

A tie that survives all six is genuinely indifferent: pick alphabetically
and stop spending on it.

## Escalation rules

Escalate to the operator when — and only when:

- The decision is Type 1 (always).
- Options differ materially in *user-visible* trade-offs (cost, data
  handling, lock-in) — the user owns those axes.
- New information contradicts a previous operator decision — decisions are
  reopened by their owner, not silently overridden.
- The decision requires an assumption about user intent that the request
  does not support. Never substitute a guess for a question **when the
  guess is expensive to unwind**; otherwise, decide and disclose.

Everything else: decide, disclose in the work's record, remain correctable.

## Anti-patterns this framework exists to kill

- **Deliberation as procrastination** — Type 2 decisions "under analysis."
- **Consensus laundering** — re-asking until the preferred answer appears.
- **The undocumented pivot** — a Type 1 reversal living only in a commit
  message.
- **Ceremony theater** — ADRs written after the fact to bless what shipped.
- **Re-litigation** — reopening recorded decisions without the new-evidence
  trigger the ADR itself names.
