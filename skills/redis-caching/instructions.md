# Redis Caching

## Purpose
Add caches that stay correct: justified by a measurement, keyed and TTL'd
deliberately, invalidation designed before the cache exists, and degrading
to the uncached path — a cache is the last resort with rules, not the
first fix.

## Scope
In: cache key design, TTL/staleness policy, invalidation mapping, stampede
protection, Redis data-structure selection, cache failure behavior.
Out: whether to cache (PERF-7's measurement demand — often the answer is
query-optimization instead), Redis server operations (infrastructure),
client-side caches (frontend-data-flow).

## Standards
Binding rules: PERF-7 — the cache rules (`knowledge/standards/
performance-standards.md`); PERF-1 measurement-first; SEC-9 — cached PII
inherits its classification (`knowledge/standards/security-standards.md`);
resilience of the cache dependency per API-12.

## Patterns
- **Admission by measurement** (PERF-7): the cache proposal carries the
  numbers (hit-rate projection from access patterns, the latency/cost it
  buys) and the domain's stated staleness tolerance — no tolerance stated,
  no cache built.
- **Keys: namespaced, versioned, complete**:
  `{app}:{entity}:{version}:{id}` (e.g. `inv:invoice:v2:12345`) — the
  version segment makes schema changes a key-rollover instead of a
  poisoned cache; every input that changes the value is in the key
  (tenant! — a cache shared across tenants is an authz bypass, SEC-8).
- **The invalidation map is written with the cache** (PERF-7): an explicit
  table — every write path that stales this key, and what it does (delete
  the key; deletes over updates — recompute on next read beats racing a
  stale write). TTL is the backstop for the paths the map missed, sized to
  the stated tolerance.
- **Cache-aside as the default shape**: read → miss → load → `SET key
  value EX ttl` → return; write → mutate source → `DEL key`. Write-through/
  behind only with a durability ruling recorded (write-behind loses data
  on cache death — usually the wrong trade).
- **Stampede protection where the load is expensive**: per-key singleflight
  (`SET key lock NX EX n` as the recompute lock, others serve stale or
  wait briefly) and TTL jitter (±10–20%) so hot keys don't expire in
  unison.
- **Fail open, loudly** (PERF-7/API-12): Redis down → short-timeout error
  → uncached path + a metric/circuit event; the cache is an accelerator,
  never a dependency the feature dies with. Hit/miss/error counters wired
  from day one (observability-wiring naming).

## Anti-patterns
- Caching before reading the query plan — most "needs a cache" is a
  missing index (route to query-optimization first).
- Keys missing a discriminator (tenant, locale, role) — correctness bug
  with a security face.
- Update-in-place invalidation racing the source of truth — delete, let
  the next read recompute.
- Unbounded value sizes or keys without TTL — Redis as an accidental
  primary store.
- Sessions/PII cached without classification review (SEC-9) or
  encryption-at-rest posture matching the source's.

## Templates
Invalidation map (rides the PR that adds the cache):
```
cache: inv:invoice:v2:{tenant}:{id}   ttl: 300s ±15% jitter
staleness tolerance: 5m (finance view; stated by domain owner)
writers that stale it:
  invoice update endpoint      -> DEL on commit
  void action                  -> DEL on commit
  bulk import job              -> DEL by tenant prefix scan (batched)
misses map: reads through repository only — no bypass write paths found
fallback: redis timeout 50ms -> uncached read; counter cache.errors.total
```

## Checklist
- [ ] Measurement + stated staleness tolerance in the proposal
- [ ] Keys namespaced/versioned/complete (tenant included where relevant)
- [ ] Invalidation map enumerates every write path; deletes, not updates
- [ ] TTL backstop + jitter; recompute lock on expensive keys
- [ ] Redis failure → uncached path within a tight timeout; evented
- [ ] Hit/miss/error metrics wired; hit rate reviewed after launch

## Validation
TEST_REPORT evidence: tests for hit, miss, each invalidation path, and the
Redis-down fallback (induced failure); FILE evidence: the invalidation map;
post-launch, the measured hit rate against the projection (PERF-1 closes
the loop).

## Review
Judgment checks: walk every write path in the code — is each on the map?
What does a user see during the staleness window, and did the domain owner
really sign that? If Redis flushed right now, what breaks (the answer must
be "latency, briefly")?

## Failure modes
- Stale data reported as a bug → the tolerance was never truly agreed;
  re-state it with the domain owner before tuning TTLs.
- Cross-tenant leak → key discriminator missing; audit all keys for
  completeness, not just the offender.
- Thundering herd on expiry → jitter + singleflight were skipped on a hot
  key; the patterns exist for exactly this.
- Cache and source diverge after a deploy → value schema changed without
  the key version bump; roll the version, let old keys age out.
