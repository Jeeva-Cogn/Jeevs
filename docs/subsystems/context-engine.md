# Context Engine

**Package:** `jeevs/context/` · **Boot position:** 9th — after tokens,
memory, and knowledge, whose services it composes.

## Purpose

The context engine decides **what the model sees** on every call. Model
quality is dominated by context quality: too little and the model guesses,
too much and attention degrades while cost climbs. The engine turns "what
should this step know?" from an ad hoc concatenation into a governed,
budgeted, provenance-tracked assembly.

## Core concepts

- **`ContextItem`** — one candidate unit: stable `key`, content, the
  producing source's `token_count` estimate, a `tier`, a `relevance` score
  (0–1), and `provenance` (source + locator) so any model claim can be traced
  back to its inputs by the verification system.
- **`ContextTier`** — packing priority classes:
  - `PINNED` — always included, never compacted: task instructions,
    governance constraints, the file actively being edited.
  - `PRIORITY` — dropped only under extreme pressure (recent step outputs).
  - `STANDARD` — the normal relevance-ranked pool (memory, knowledge, code).
  - `OPPORTUNISTIC` — included only if space remains (style examples,
    tangential references).
- **`ContextSource`** (protocol) — a producer of candidates. Memory,
  knowledge, workflow state, and plugins all implement it. Sources return
  *candidates*; only the assembler decides inclusion — no source can force
  its content in (except by the pinned tier, which core sources use
  sparingly and plugins should almost never use).

## Packing algorithm

Given a `ContextQuery` (purpose + description of the step) and a token
envelope granted by the token engine:

1. Collect candidates from every registered source.
2. Include all `PINNED` items. If pinned alone exceeds the envelope, raise
   `ContextOverflowError` — the workflow engine must **split the step**
   rather than let the OS silently truncate instructions. Silent truncation
   of instructions is the worst failure mode a context system can have.
3. Sort the rest by tier, then relevance descending; pack greedily while
   items fit.
4. Drop anything below the configured `min_relevance` **even if space
   remains** — irrelevant context is worse than absent context: it dilutes
   attention and invites the model to use it.
5. Return `AssembledContext` with the packed items, totals, and the keys of
   everything dropped — the drop list is observability, feeding metrics and
   post-hoc "why didn't the model know X?" debugging.

The envelope itself is `context.max_context_tokens` minus
`reserved_output_tokens`, further reduced when the step's remaining budget is
smaller.

## Hook integration

Assembly runs inside `PRE_CONTEXT_ASSEMBLY` / `POST_CONTEXT_ASSEMBLY`:

- Pre: plugins inject candidates (e.g. a repo-conventions plugin adds the
  project style guide) or adjust the query.
- Post: redaction strips anything that must not reach the model; governance
  can veto an assembly that violates policy (e.g. secrets detected).

## Compaction

When the token engine signals `tokens.compaction.triggered`, the context
engine tightens: relevance floors rise, `OPPORTUNISTIC` disappears,
`STANDARD` shrinks, and long-lived conversational context is summarized
(a `SUMMARIZATION`-class model call, itself budgeted and routed). `PINNED`
is never compacted — by definition.

## Token estimates

Sources estimate their own items' `token_count` (they know their content);
the assembler trusts estimates for packing, and the token engine reconciles
against actuals after the call. Persistent estimate bias shows up in metrics
as a divergence between packed totals and charged totals, and is fixed at the
source, not papered over in the assembler.

## Design rules

1. Callers never query memory or knowledge directly — recall flows through
   assembly, so it is always ranked, budgeted, and hook-governed.
2. Every item has provenance; an unattributable context item is a defect.
3. Relevance scoring is the source's job, tier policy is the assembler's,
   and the budget is the token engine's — three concerns, three owners.

## Phase roadmap

Phase 1: contracts and the reference greedy assembler. Phase 3: learned
relevance calibration from step outcomes (items that correlated with gate
failures rank down), summarization-based compaction implementation.
