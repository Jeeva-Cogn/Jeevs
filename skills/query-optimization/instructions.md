# Query Optimization

## Purpose
Make PostgreSQL queries meet their latency budgets with evidence: captured
plans before and after, indexes justified by named queries, and N+1 shapes
eliminated at the source.

## Scope
In: EXPLAIN-driven diagnosis, index design, plan-shape correction, N+1
elimination, pagination performance at depth.
Out: schema redesign (relational-schema-design), session/transaction
correctness (sqlalchemy-data-access), server tuning and pooling
(database-operations).

## Standards
Binding rules: DB-7/8 (`knowledge/standards/database-standards.md`);
PERF-1/4/6 (`knowledge/standards/performance-standards.md`); Article I —
"faster" carries numbers (`knowledge/dna/engineering-constitution.md`).

## Patterns
- **Measure on production-shaped data**: `EXPLAIN (ANALYZE, BUFFERS)` on a
  realistic copy — the planner's choices depend on statistics, and a dev
  database with 100 rows proves nothing (MIG-6 thinking applied to perf).
- **Read plans for the four killers**: sequential scan on a large filtered
  table (missing/unusable index), row-estimate vs actual off by orders of
  magnitude (stale stats → `ANALYZE`; or correlated predicates), nested
  loop over thousands of outer rows (join order/estimates), sort spilling
  to disk (`work_mem` interplay — flag to database-operations rather than
  bumping globally).
- **Index to the query, not the column**: composite indexes ordered
  equality-first-then-range (`(tenant_id, issued_at)` for
  `tenant = ? AND issued_at > ?`); partial indexes for skewed predicates
  (`WHERE deleted_at IS NULL`); covering (`INCLUDE`) when the plan is one
  heap fetch away from index-only.
- **N+1 elimination at the ORM layer**: statement-count evidence (echo
  capture) before/after; batch with `selectinload`/joins per the
  sqlalchemy-data-access patterns.
- **Keyset pagination for depth**: `WHERE (issued_at, invoice_id) <
  (:cursor_at, :cursor_id) ORDER BY issued_at DESC, invoice_id DESC LIMIT n`
  — OFFSET at depth reads and discards everything it skips.

## Anti-patterns
- Adding an index because a query is slow, without reading the plan —
  indexes are write-cost paid forever (DB-8).
- Wrapping the indexed column in a function/cast in the predicate — the
  index becomes unusable; fix the predicate or index the expression.
- `SELECT *` on wide tables feeding narrow needs — kills index-only scans
  and inflates transfer.
- "Fixed" by caching before the query itself was examined (PERF-7 is the
  last resort, this skill is the first).
- Benchmarking with cold-vs-warm cache uncontrolled — state BUFFERS and
  repetitions in the evidence.

## Templates
Evidence artifact shape for every optimization:
```
query: list invoices by tenant, issued window   (routers/invoices.py:list)
volume: 4.2M rows, tenant skew max 180k
before: EXPLAIN (ANALYZE, BUFFERS) -> seq scan, 1840ms, 312k buffers  [file]
change: create index invoices_tenant_issued_idx on invoices (tenant_id, issued_at desc)
after:  index scan, 11ms, 96 buffers                                   [file]
budget: p95 < 300ms  -> met
write cost: +1 index on hot insert path, measured +3% insert latency
```

## Checklist
- [ ] Plan captured before any change, on realistic volume
- [ ] Every new index names the query it serves (DB-8)
- [ ] Estimate-vs-actual sanity-checked; `ANALYZE` run when off
- [ ] Statement counts captured for N+1 fixes
- [ ] Pagination is keyset (or justified offset with a depth cap)
- [ ] Write-path cost of new indexes measured, not assumed

## Validation
Before/after `EXPLAIN (ANALYZE, BUFFERS)` outputs captured as FILE evidence;
the improvement stated numerically against the budget; the regression test
(query under volume fixture meets budget) added where the suite supports it.

## Review
Judgment checks: is the fix the query or the *shape* (missing constraint,
wrong access pattern → escalate to schema design)? Does the index overlap an
existing one (drop the subsumed)? Will the plan survive 10× volume, or does
it merely fit today's statistics?

## Failure modes
- Fast in staging, slow in production → statistics/volume mismatch; the
  rehearsal-data rule exists for this.
- Plan regresses after bulk load → autovacuum/ANALYZE lag; hand to
  database-operations with the evidence.
- Index unused → predicate shape mismatch (function-wrapped, type cast) or
  low selectivity; read the plan, don't add another index.
- Locking during index creation on a hot table → `CREATE INDEX CONCURRENTLY`
  via the migration path (schema-migration owns the sequencing).
