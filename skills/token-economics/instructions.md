# Token Economics

## Purpose
Turn the token ledger into decisions: spend analysis by model and task
class, estimate calibration from actuals, threshold tuning, and routing
rebalances proposed with evidence — because a workflow that got costlier
without getting better failed a budget.

## Scope
In: spend analysis, estimate-vs-actual bias, budget/threshold calibration,
cost-per-outcome trends, routing-efficiency proposals.
Out: context quality (context-engineering — the sibling), applying routing
changes (operator decision, always), provider pricing tables (external;
this skill works in tokens and relative cost units).

## Standards
Binding rules: PERF-10 (`knowledge/standards/performance-standards.md`);
the token engine's design (`docs/subsystems/token-engine.md` — scopes,
thresholds, estimate-then-reconcile); routing proposals are proposed-never-
self-applied (`docs/subsystems/model-routing.md` roadmap rule).

## Patterns
- **The unit is tokens-per-verified-outcome**, not tokens: spend divided by
  gate-passed steps (or completed directives) per class — a falling token
  count with a falling pass rate is a regression wearing a savings costume.
- **Ledger first, always**: every number reproducible from
  `spend_by_model()` aggregates and metrics snapshots; a cost claim without
  ledger lineage is not a finding (Article I).
- **Estimate bias as a managed quantity**: per class, plot estimate vs
  actual; persistent bias >±25% recalibrates the defaults
  (`prime.default_step_*_tokens` or per-spec budgets) — optimistic
  estimates cause mid-run budget escalations; pessimistic ones block
  affordable work.
- **Threshold tuning by event frequency**: warn/compact events should be
  rare-but-real; zero crossings means thresholds are decorative, constant
  crossings mean budgets are undersized — both are calibration findings.
- **Routing efficiency review**: spend × class × model against gate
  outcomes; the canonical finding shapes — mechanical classes on premium
  models (downshift candidate), premium classes failing gates on the
  cheap fallback (fallback depth or rule problem). Proposals carry the
  spend table and the predicted delta; the operator applies.
- **Safety factor as the retry budget**: the estimate safety margin is what
  makes retries affordable without escalation; tune it from observed
  retry rates, not sentiment.

## Anti-patterns
- Cost reviews in currency without the token lineage — prices move,
  ledgers don't lie.
- Optimizing spend by starving context — that's context-engineering's
  quality-per-token question; coordinate, don't slash.
- Averages over classes — one PROGRAM directive drowns fifty TRIVIAL ones;
  segment by class and percentile like latency (PERF-3 thinking).
- Applying a routing change because the analysis was convincing — it is
  an operator decision by standing rule.
- Chasing single-run outliers — trends over windows; outliers get
  root-caused, not tuned around.

## Templates
Spend review shape:
```
window: 2 weeks, 214 directives
                     tokens    /verified step   gate pass
code_generation       9.4M          31k            94%
deep_reasoning        6.1M         118k            97%
summarization         2.2M          9k             —      <- on sonnet: 71% of
                                                             summarization spend
finding 1: summarization routed to claude-sonnet-5 by fallback 63% of the
  time (haiku rate-limit window) — propose raising haiku concurrency or
  accepting sonnet with a 2.4x class cost; table attached
finding 2: estimate bias code_generation +41% (optimistic) — raise
  default_step_output_tokens 8k->11k; predicted escalations/wk 6->1
```

## Checklist
- [ ] Every figure reproducible from ledger/metrics artifacts (cited)
- [ ] Segmented by task class; percentiles not means
- [ ] Tokens-per-verified-outcome computed, not just totals
- [ ] Estimate bias per class with the recalibration proposal
- [ ] Threshold-crossing frequencies reviewed
- [ ] Routing findings end in proposals with predicted deltas — never edits

## Validation
FILE evidence: the review artifact with its source aggregates attached;
after adopted calibrations, the follow-up window comparison proving the
predicted delta (escalation counts, bias, spend) materialized.

## Review
Judgment checks: does any saving trade against a quality signal (gate pass,
verification failures, retry counts)? Is the window representative of the
task mix? Would the proposal survive the provider changing relative prices
(tokens vs cost-units separation keeps it honest)?

## Failure modes
- Savings that shift cost (smaller budgets → more escalations → operator
  time) → count escalations as cost in every proposal.
- Calibration chasing a moving mix → recalibrate on stable windows; annotate
  mix changes in the review.
- Double-counting fallback spend → ledger charges by actual model; the
  analysis must join on routing events, not assumptions.
- Invisible spend (uncharged calls) → by OS invariant nothing is uncharged;
  a gap here is a platform defect to escalate, not a footnote.
