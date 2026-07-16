---
domain: production
authority: 0.9
---

# Migration Standards

Rules for changing things that hold state or serve consumers you don't
control: database schemas, stored data, published APIs, file formats,
queues. Migrations are where "data outlives code" gets operational. Rule
ids: `MIG-n`. Constitution Article VI (reversible or declared one-way)
governs all of them.

## Schema migrations

- **MIG-1 — Every schema change is a migration file** (Alembic in Python
  services), sequential, committed with the code that needs it, applied by
  tooling — never by hand-run SQL in production. The schema in any
  environment is exactly "migrations applied so far", reproducible from
  zero.
- **MIG-2 — Migrations are separated by kind:** *schema* migrations
  (structure) and *data* migrations (backfills, transforms) are different
  files with different rules — data migrations are idempotent, batched
  (bounded transactions, no table-length locks), progress-observable, and
  resumable, because they fail halfway in production, not in dev.
- **MIG-3 — Expand → migrate → contract, always, for anything a running
  system reads:** add the new (column/table/field, nullable or defaulted)
  → dual-write/backfill → switch readers → *only then* remove the old, at
  least one release later. Rename-in-place and drop-with-deploy assume a
  deployment atomicity that does not exist; both fail review for
  production systems.
- **MIG-4 — Every migration ships its down-path or its confession:** a
  tested rollback, or an explicit one-way declaration in the migration
  plus an ADR saying why and what the contingency is instead (restore
  point, forward-fix plan). "Rollback: TODO" is Article VI noncompliance.
- **MIG-5 — Destructive steps are quarantined and escalated:** dropping
  columns/tables, irreversible transforms — separate migration, CRITICAL
  risk (Article V), run only after the contract phase proves nothing
  reads the old shape, with a fresh backup verified first (DB-10/11).

## Rehearsal and verification

- **MIG-6 — Production migrations are rehearsed on production-shaped
  data** (a restored copy or staging with realistic volume) before the
  real run — measuring duration, locks, and the down-path too. The
  rehearsal record is the migration's Article-I evidence.
- **MIG-7 — A migration has a runbook entry** (DOC-4): pre-checks, the
  command, verification queries (row counts, invariants) after each
  phase, the abort criteria, and the rollback trigger. Whoever runs it —
  human or agent — follows the runbook, not memory.

## Contract (API/format) migrations

- **MIG-8 — Published contracts change by version + deprecation window,
  never in place** (API-6): ship the new version, mark the old deprecated
  (headers/changelog/docs) with a stated sunset date sized to consumer
  reality, watch usage metrics fall, then retire. Breaking an in-support
  contract is a HIGH-risk action requiring explicit approval.
- **MIG-9 — Serialized formats carry versions from v1** (events, files,
  queue messages, exports) and readers tolerate one version back —
  because during any deploy, old and new code coexist and both will read
  what the other wrote (the same coexistence that forces MIG-3).

## Code migrations

- **MIG-10 — Large refactors move like data migrations:** incremental
  (module by module behind stable seams), shippable at every intermediate
  state, old path deleted only after the new one carries the traffic.
  A long-lived migration branch is MIG-3's anti-pattern in git form
  (GIT-5). Migration progress is tracked visibly — a half-migrated
  codebase with no owner and no finish line is worse than either
  endpoint.
