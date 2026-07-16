---
domain: software-engineering
authority: 0.9
---

# Performance Standards

Performance follows measurement (coding philosophy); these rules make the
measurements and budgets concrete. Rule ids: `PERF-n`.

## The measurement discipline

- **PERF-1 — No optimization without a measurement; no performance claim
  without evidence.** "Faster" in a PR description carries the before/after
  numbers and the method (Article I). Superstition patterns —
  micro-optimizing cold paths, caching unmeasured hot spots — fail review
  even when harmless, because they cost clarity for nothing.
- **PERF-2 — Budgets are set at design time, per surface, and recorded**
  in the service/app README. Defaults when a project hasn't set its own:

  | Surface | Default budget |
  |---|---|
  | API endpoint (interactive) | p95 < 300 ms, p99 < 1 s at expected load |
  | API endpoint (bulk/report) | declared per endpoint, always paginated |
  | Flutter frame build | 16 ms (60 Hz) — jank is a budget breach |
  | App cold start | < 2 s to first meaningful frame |
  | Background job | declared per job; runtime alerting past 2× |
  | AI-step token spend | its `StepSpec` budget — tokens are latency & money |

  A budget without an alert (or a gate check) is decoration.
- **PERF-3 — Measure at the percentile that hurts:** p95/p99, not means —
  means hide every incident. Load-test evidence is required before first
  release of a hot path and after changes to one (the `PERF` evidence rides
  the PR like test evidence).

## Design-time rules (the free wins taken up front)

- **PERF-4 — Algorithmic shape is chosen, not inherited:** complexity
  class of the hot loop, N+1 elimination (DB-7), batch-over-chatter for
  network and DB round trips. These are review findings at design time
  because they cost 10× to retrofit.
- **PERF-5 — Everything unbounded is bounded:** pagination on collections
  (API-10), limits on uploads and batch sizes, lazy construction for long
  lists (FLT-12), timeouts on every wait (API-12). Unbounded work is not a
  performance bug, it is an availability bug on a delay.
- **PERF-6 — The database does data work:** filtering, sorting,
  aggregation happen in the store with index support (DB-8) — not by
  loading rows into application memory to loop over them.

## Caching — the last resort with rules

- **PERF-7 — A cache is added only when:** a measurement demands it
  (PERF-1), the staleness window is stated and acceptable to the domain,
  and **invalidation is designed before the cache is written** — key
  scheme, TTL, and the explicit list of writes that must invalidate.
  A cache without an invalidation story is a correctness bug scheduled for
  production. Cache failures degrade to the uncached path, never to an
  error.

## Runtime accountability

- **PERF-8 — Hot paths are observable:** duration histograms with
  canonical names on every budgeted surface, so a regression is a
  dashboard line — not a user report. Regressions past budget are treated
  as failures (red-build class for the owning surface), triaged with
  profiler/trace evidence, not guesses.
- **PERF-9 — Resource ceilings are explicit:** connection pools (DB-9),
  worker counts, queue depths, memory limits — each sized against a stated
  assumption, so the day the assumption breaks, the setting is findable
  and the reasoning is attached.
- **PERF-10 — Token performance is performance:** context assembled per
  the tier rules (no opportunistic padding), models routed per task class
  (routing table owns cost), spend regressions per task visible in
  `tokens.spent.total` — a workflow that got 3× costlier without getting
  better failed a budget like any latency breach.
