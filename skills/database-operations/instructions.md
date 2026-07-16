# Database Operations

## Purpose
Operate PostgreSQL so that backups are proven by restore, connections are
bounded by design, retention is executed policy, and destructive
operations pass through guardrails — the data layer's production
discipline.

## Scope
In: connection pooling, backup automation and restore rehearsal, retention
execution, maintenance posture (vacuum/analyze awareness), destructive-op
guardrails, operational runbooks.
Out: schema change (schema-migration), query tuning (query-optimization),
the policies' content (data owners state retention/RPO/RTO; this skill
executes them).

## Standards
Binding rules: DB-9..12 (`knowledge/standards/database-standards.md`);
Article V — destructive = CRITICAL risk
(`knowledge/dna/engineering-constitution.md`); DOC-4 runbooks
(`knowledge/standards/documentation-standards.md`); PERF-9 explicit
ceilings.

## Patterns
- **Pool math before pool config** (DB-9): per-replica pool × replicas +
  admin/headroom ≤ `max_connections`; checkout timeout set so exhaustion
  is a fast error with telemetry (checkout-wait histogram), not a hang.
  PgBouncer (transaction pooling) when connection counts outgrow Postgres;
  session-state features (advisory locks, LISTEN) then need explicit
  rulings.
- **A backup is a restore that hasn't happened yet** (DB-10): automated
  base backups + WAL archiving sized to the stated RPO; the *rehearsal* —
  restore to a scratch target, run verification queries (row counts,
  invariants, latest-timestamp lag), record duration vs RTO — on a
  schedule, captured. Untested backups are hopes (Article I).
- **Retention as executed policy** (DB-12): scheduled jobs enforce the
  stated windows (batched deletes per MIG-2 discipline, or partition
  dropping where volumes justify partitioning); every purge logs what and
  how much.
- **Destructive guardrails** (DB-11/Article V): production DDL/DML outside
  migrations happens through a reviewed-script path — the script states
  its expected row counts, runs in a transaction with the count check
  before commit, and requires the CRITICAL-risk escalation with a
  verified-fresh backup. `WHERE`-less UPDATE/DELETE never survives review.
- **Maintenance awareness, not knob-worship**: watch dead-tuple ratios,
  autovacuum lag on hot tables, and bloat trends via the standard stats
  views; interventions (per-table autovacuum tuning) are recorded with
  their evidence, and plan regressions after bulk loads route to
  `ANALYZE` first.
- **Runbooks for everything operated** (DOC-4): restore, failover posture,
  pool exhaustion, replication lag — numbered steps, verification per
  step, tested by someone following them cold.

## Anti-patterns
- Backups configured once, restored never (DB-10's whole point).
- Pool sizes copied from blog posts — the math has your numbers in it.
- Hand-run production SQL from a psql prompt "just this once" (DB-11).
- Retention policy in a doc, data immortal in practice.
- `max_connections` raised to absorb a leak — capacity is not a leak fix
  (the vitals rule, database edition).

## Templates
Restore rehearsal record:
```
store: invoice-db (primary)         schedule: monthly + before majors
backup: base 2026-07-12 + WAL to 2026-07-14T09:00Z
target: scratch instance (same version/extensions)
result: restored in 22m (RTO 45m) to 09:00Z (RPO 15m -> achieved 4m lag)
verify: row counts match source snapshot ±replication window; invariants
        (FK spot checks, latest created_at) pass          [query outputs]
issues: none | runbook step 4 clarified (WAL path)         [runbook diff]
```

## Checklist
- [ ] Pool sized by arithmetic against max_connections; checkout timeout + telemetry
- [ ] Backups automated; WAL archiving matches stated RPO
- [ ] Restore rehearsal on schedule; latest record within its window
- [ ] Retention jobs running; purges logged and batched
- [ ] Destructive-script path: review + escalation + count-check + fresh backup
- [ ] Runbooks current for restore/failover/pool-exhaustion

## Validation
COMMAND evidence: the rehearsal record with verification query outputs;
pool telemetry showing bounded checkouts under load (with load-testing);
a dry-run of the destructive-script path demonstrating the guardrails.

## Review
Judgment checks: if the primary died now, walk the runbook — where does it
lie? Do RPO/RTO numbers trace to *stated* policy or inherited defaults? Is
any retention exemption ("keep forever") a decision someone made or an
absence of one?

## Failure modes
- Restore fails at the worst moment → version/extension drift between
  prod and rehearsal target; the rehearsal environment tracks prod
  deliberately.
- Pool exhaustion cascade → sessions held across external awaits (route
  to sqlalchemy-data-access) or undersized math; telemetry says which.
- Purge job locks the table → batching discipline slipped; MIG-2's rules
  apply to retention too.
- Guardrail bypass under pressure → the escalation path *is* the fast
  path (REL-2's lesson); there is no faster one to offer.
