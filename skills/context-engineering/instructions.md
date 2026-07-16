# Context Engineering

## Purpose
Tune what models see: audit assembled context against outcomes, calibrate
relevance floors and tiers, design compaction that preserves decisions —
because irrelevant context is worse than absent context.

## Scope
In: assembly audits, relevance calibration, pinning policy, pruning,
compaction/summarization strategy, context-budget sizing.
Out: retrieval mechanics (retrieval-pipeline feeds candidates), token
spend analysis (token-economics — the sibling: it owns cost, this owns
quality-per-token), prompt structure (prompt-engineering).

## Standards
Binding rules: the context engine's design is the house model —
`docs/subsystems/context-engine.md` (tiers, floors, overflow semantics);
PERF-10 (`knowledge/standards/performance-standards.md`); PRM-9
(`knowledge/standards/prompt-standards.md`).

## Patterns
- **Audit from the drop-lists**: the assembler records what was packed and
  what was dropped. Correlate per step: items present in failing runs and
  absent in passing ones (and vice versa) — pruning recommendations cite
  this data, never taste (the org's context-optimization mandate).
- **Pinning is a budget, not an honor**: pinned content is the floor every
  call pays; keep it to instructions, hard constraints, and the active
  artifact. Everything else competes on relevance. Review pinned sets
  quarterly-by-cadence like dependencies.
- **Relevance floors kill the long tail**: below-floor items are dropped
  even when space remains; calibrate the floor by outcome correlation, not
  by fill rate — a fuller window is not a better one.
- **Compaction preserves decisions, drops narration**: summarize
  conversation/history by extracting decisions, constraints, open
  questions, and artifact states; process narration ("then I looked
  at...") compresses to nothing. Summaries are model calls — budgeted,
  routed to the summarization class, and their fidelity spot-checked.
- **Structure beats prose in context**: the same facts as a table/labeled
  list retrieve better attention per token than paragraphs; prefer
  structured working-state documents over transcript accumulation.
- **Estimate honestly, reconcile always**: token counts per item come from
  the producing source; persistent estimate bias shows up as packed-vs-
  charged divergence and is fixed at the source.

## Anti-patterns
- "More context can't hurt" — it dilutes attention and invites misuse of
  irrelevant material; the floor rule exists for this.
- Pinning by importance-feeling rather than per-call necessity.
- Compacting by truncation (first/last N) — decisions die randomly.
- Summaries of summaries without fidelity checks — drift compounds.
- Tuning without the drop-lists — changes become superstition.

## Templates
Audit finding shape:
```
step class: code_generation (fastapi work), 40 runs sampled
observation: knowledge chunks from domain 'flutter' packed in 12/40 runs
             (avg 1.9k tokens); zero correlation with gate pass; floor 0.35
recommendation: raise cross-domain penalty in source scoring; expected
                saving ~1.9k tokens/run at no quality cost
evidence: packed-inventory + gate outcomes table [file]
status: proposed -> A/B over next 40 runs -> adopt/revert by data
```

## Checklist
- [ ] Drop-lists and packed inventories captured for the audited class
- [ ] Every recommendation cites outcome correlation
- [ ] Pinned set reviewed: each item justified per-call
- [ ] Floor changes A/B'd against gate/verification outcomes
- [ ] Compaction preserves decision records verbatim; fidelity sampled
- [ ] Estimate bias measured (packed vs charged) and routed to sources

## Validation
FILE evidence: the audit artifact linking each recommendation to data; for
adopted changes, the before/after window comparison (tokens per step,
gate pass rate) as the outcome proof.

## Review
Judgment checks: would the recommendation survive a different sample window
(seasonality of task mix)? Is any saving actually a shift (dropped context
forcing re-derivation — visible as output-token growth)? Does the pinned
set still fit its own budget on the smallest envelope in use?

## Failure modes
- Quality regression after pruning → the correlation was confounded;
  revert by the A/B design (this is why adopt-by-data, not by argument).
- Context overflow errors on pinned-only → pinned budget exceeded the
  envelope; split the step (the engine's overflow semantics say so, don't
  compress instructions).
- Compaction losing constraints → constraints belong in the pinned tier,
  not the compactable history.
- Savings vanish under a new task mix → calibration is per-class; re-run
  the audit when the mix shifts.
