# Model Routing System

**Package:** `jeevs/routing/` · **Boot position:** 10th — reads tokens and
context, serves workflow.

## Purpose

Routing separates *what kind of thinking a step needs* from *which model
provides it*. Workflow steps declare a `TaskClass`; the router owns the
mapping to concrete model ids. Upgrading to a new model generation or
rebalancing cost is then a routing-table change — one reviewable spot — and
never an edit to workflow definitions, skills, or (in Phase 2) agent code.

## Task classes

The closed vocabulary of cognitive work:

| Class | Meaning | Default primary |
|---|---|---|
| `DEEP_REASONING` | architecture, hard debugging, design trade-offs | `claude-fable-5` |
| `CODE_GENERATION` | implementing well-specified changes | `claude-sonnet-5` |
| `CODE_REVIEW` | judging diffs against standards | `claude-sonnet-5` |
| `SUMMARIZATION` | compaction, digests, extraction | `claude-haiku-4-5-20251001` |
| `CLASSIFICATION` | labeling, triage, small decisions | `claude-haiku-4-5-20251001` |
| `CONVERSATION` | user-facing dialogue (Prime, Phase 2) | `claude-fable-5` |

The defaults reflect the standing policy: **frontier capability where
judgment compounds** (architecture, the user-facing voice), **the balanced
tier for the volume work** (generation, review), **the fast tier where the
task is mechanical** (summarization, classification). Installations override
via `ModelRouter.set_rule` — typically from a plugin — not by editing this
table's consumers.

## Model profiles

`ModelProfile` records the operationally relevant facts per model id:
context window, max output, tool support, and a **relative** `cost_tier`
(1 = cheapest). Exact prices deliberately live outside the OS — they change
too often to hard-code; the metrics layer applies externally maintained
rates. Reference profiles for the current Anthropic family ship as
`DEFAULT_PROFILES`; keeping them in sync with provider-published limits is an
installation responsibility (config or plugin).

## Selection algorithm

For a `RoutingRequest` (task class, assembled context size, remaining
budget, expected output):

1. Look up the class's `RoutingRule` → candidate chain = primary +
   fallbacks, capped at `max_fallback_depth`.
2. Reject candidates whose **context window** cannot hold context + expected
   output.
3. Reject candidates the **remaining budget** cannot afford.
4. Take the first survivor. `routing.model.selected` is emitted; a
   non-primary choice also emits `routing.model.fallback`.
5. No survivor → `NoRouteError` carrying every rejection reason — the
   workflow engine surfaces this as a structured step failure (usually
   resolved by compaction, a budget extension, or splitting the step).

**Runtime failures** (rate limit, overload) re-enter the router with the
failed model in `skip`, walking down the chain deterministically. Fallbacks
are for *availability*; they are not silent quality downgrades — a fallback
that would cross task-class intent (e.g. deep reasoning landing on the fast
tier) is a rule-authoring error, which is why chains are explicit rather
than derived.

## Budget-pressure downshift

After a budget's warn threshold (`tokens.budget.threshold`), the router may
prefer a cheaper candidate *within the same rule's chain* for downshiftable
classes (summarization, classification). Classes where quality is the point
(deep reasoning) never downshift implicitly — spending less on judgment is a
human decision.

## Interactions

- **tokens** — affordability check per request; spend-by-model feeds routing
  efficiency review.
- **context** — assembled size is a routing input; oversized context is
  routing's most common rejection.
- **workflow** — `StepSpec.task_class` is the only routing knowledge a step
  carries.
- **plugins** — register profiles/rules via the `routing-profile`
  capability (new providers, local models, installation policy).
- **metrics** — `routing.fallbacks.total`; fallback spikes are the early
  signal of provider trouble.

## Design rules

1. No model id string outside the routing table. A hard-coded model anywhere
   else is a review-blocking defect.
2. Task classes are closed and few. A new class must represent a genuinely
   different *kind* of thinking, not a new topic.
3. Every routing decision is evented and attributable to its rule.

## Phase roadmap

Phase 1: classes, profiles, rules, selection, fallback. Phase 2: Prime's
planning assigns task classes. Phase 3: outcome-aware routing review (gate
failure rates by model × class feed rule tuning — proposed to the operator,
never self-applied).
