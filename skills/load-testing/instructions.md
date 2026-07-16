# Load Testing

## Purpose
Verify capacity at the percentile that hurts: design load against stated
budgets, capture p95/p99 under realistic mixes, and turn "it feels slow"
into a numbered, owned finding — or a closed non-issue.

## Scope
In: load-test design, workload modeling, percentile capture and
interpretation, capacity sizing evidence, performance regression triage.
Out: fixing what's found (query-optimization, resilience-patterns, the
owning specialists), the budgets themselves (owners state them; this skill
verifies), production traffic management.

## Standards
Binding rules: PERF-1..3, PERF-9
(`knowledge/standards/performance-standards.md`); Article I — every
capacity claim carries its run; DB-9 pool math
(`knowledge/standards/database-standards.md`).

## Patterns
- **Model the workload, not a number**: a load test is a request *mix*
  (read/write ratio, hot endpoints, payload sizes, think times) at a
  stated concurrency — "1000 RPS of GET /health" validates nothing.
  Derive the mix from real traffic where it exists; state assumptions
  where it doesn't.
- **Percentiles, medians, never means** (PERF-3): report p50/p95/p99 +
  error rate over the run; means hide every incident. Warm-up excluded
  from the window; run length long enough to catch periodic effects
  (GC, connection recycling).
- **Locust as the house tool**: scenario classes encode the mix; runs are
  scripted (headless, fixed seed where randomness matters) so results are
  reproducible CI-side artifacts, not laptop lore.
- **Test the tiers separately, then together**: endpoint-level (is this
  route within budget?), service-level (the mix at target concurrency),
  and saturation (ramp until the knee — the capacity number is where p95
  breaches budget, recorded with the limiting resource).
- **Find the limiting resource, name it** (PERF-9): pair every run with
  resource telemetry (CPU, pool checkouts, queue depths from
  observability-wiring); "we saturate at 480 RPS because the DB pool of 20
  exhausts" is a finding — "it got slow" is not.
- **Environment honesty**: production-shaped data volumes (the
  query-optimization rule), production-like resources or an explicitly
  stated scale factor; a laptop run extrapolated silently is fiction.

## Anti-patterns
- Load-testing the happy path only — error paths and timeouts under load
  are where systems actually die.
- Ramping concurrency and reading throughput without watching latency —
  the knee is the number that matters.
- Coordinated-omission blindness: fixed-rate arrivals matter; a stalled
  client that stops sending hides the stall from its own stats (use
  arrival-rate shaping where the tool supports it, or state the
  limitation).
- One run as truth — repeat; variance is data.
- Testing through caches warmed to unrealistic hit rates.

## Templates
Run report:
```
surface: invoice-api service mix v3 (70% list, 20% detail, 10% create)
env: staging @ prod-shaped data (4.1M invoices), 2 replicas, pool 20
budget: p95 < 300ms @ 200 concurrent, error rate < 0.5%
result: p50 84ms  p95 241ms  p99 480ms  errors 0.1%   PASS  [run artifacts]
saturation: knee at ~340 concurrent; limiter: DB pool checkout wait
            (pool 20 x 2 replicas; checkout p95 190ms at knee)
recommendation: pool 20->30 per replica after DB max_connections check
                (database-operations); re-run to confirm knee moves
```

## Checklist
- [ ] Workload mix stated and justified; assumptions explicit
- [ ] Data volumes production-shaped; environment scale factor stated
- [ ] Warm-up excluded; run length justified; repeated
- [ ] p50/p95/p99 + errors against the stated budget
- [ ] Limiting resource identified from paired telemetry
- [ ] Findings routed to owners; the report closes or opens work, never
      just exists

## Validation
COMMAND/FILE evidence: the scripted run (tool, scenario, parameters) and
its report with percentiles vs budget; the paired resource telemetry for
the saturation claim.

## Review
Judgment checks: does the mix resemble reality or convenience? Is the knee
explained by a named resource or just observed? Would the recommendation
survive the next 10× data growth, or is it a knee relocation?

## Failure modes
- Staging passes, production falls over → scale factor unstated or data
  volumes toy-sized; environment honesty is the discipline.
- Improvements measured against different mixes → the scenario is
  versioned; deltas compare same-version runs only.
- Load generator saturates first → watch the generator's own resources;
  distribute or scale it before believing a plateau.
- Numbers without owners → every breach names the surface's owner; the
  report ends in routed work (the org's collaboration paths exist for
  this).
