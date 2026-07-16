# Schema Migration

## Purpose
Change database schemas while systems run, with Alembic migrations that are
sequenced expand-migrate-contract, rehearsed on production-shaped data, and
reversible — or explicitly declared one-way with the contingency recorded.

## Scope
In: Alembic authoring, migration sequencing, data backfills, rollback paths,
rehearsal, destructive-step quarantine, migration runbooks.
Out: target design (relational-schema-design), release coordination
(release-orchestration), backup/restore infrastructure (database-operations).

## Standards
Binding rules: MIG-1..7 (`knowledge/standards/migration-standards.md`);
DB-11 destructive guardrails (`knowledge/standards/database-standards.md`);
Constitution Articles V and VI (`knowledge/dna/engineering-constitution.md`).

## Patterns
- **Expand → migrate → contract, always** (MIG-3): add nullable-or-defaulted
  new shape; dual-write/backfill; switch readers; contract in a *later
  release* once nothing reads the old shape. Renames are add+backfill+drop,
  never `ALTER ... RENAME` on a live system.
- **Schema and data migrations are separate files** (MIG-2): data
  migrations are idempotent (`WHERE new_col IS NULL`), batched
  (`LIMIT`-loop with commit per batch, no table-length locks), and
  resumable — they fail halfway in production, not in dev.
- **Postgres-safe DDL**: adding a column with a *constant* default is
  metadata-only on PG11+; adding NOT NULL to an existing column goes
  `ADD CONSTRAINT ... CHECK (col IS NOT NULL) NOT VALID` →
  `VALIDATE CONSTRAINT` (seqscan without exclusive lock) → optionally
  `SET NOT NULL`. Index creation on hot tables uses
  `CREATE INDEX CONCURRENTLY` (outside the transaction — Alembic:
  `op.execute` with autocommit block).
- **Down-path or confession** (MIG-4): every revision's `downgrade()` is
  real and rehearsed, or the revision docstring declares one-way with the
  contingency (restore point + forward-fix plan) and an ADR reference.
- **Destructive steps quarantined** (MIG-5): drops live in their own
  revision, run only after the contract phase proves nothing reads the old
  shape, behind the CRITICAL-risk escalation with a verified backup.

## Anti-patterns
- Autogenerate output committed unread — autogenerate is a draft, not an
  author.
- One revision mixing DDL, backfill, and drop — unsequencable and
  unrehearsable.
- `server_default=now()`-style volatile defaults where a backfill was
  intended — pins one timestamp forever or rewrites the table; be explicit.
- Long-running UPDATE without batching — lock queue behind it is the outage.
- "Rollback: restore from backup" as the *primary* down-path for a routine
  change.

## Templates
```python
"""add invoices.settlement_ref (expand phase 1/3; contract in a later release)

Rehearsed: 2026-07-xx on prod-shaped copy, up 4m10s / down 22s, no lock waits.
Rollback: downgrade drops column; safe while no reader deployed.
"""
def upgrade() -> None:
    op.add_column("invoices", sa.Column("settlement_ref", sa.Text(), nullable=True))

def downgrade() -> None:
    op.drop_column("invoices", "settlement_ref")
```
Runbook entry per production migration (MIG-7): pre-checks (replication lag,
long transactions), the command, verification queries (row counts,
constraint validity), abort criteria, rollback trigger.

## Checklist
- [ ] Sequenced expand/migrate/contract across releases (MIG-3)
- [ ] Data migrations idempotent, batched, resumable (MIG-2)
- [ ] Down-path tested, or one-way declared with contingency (MIG-4)
- [ ] Hot-table DDL uses the lock-safe forms above
- [ ] Destructive steps isolated + escalated with backup verified (MIG-5, DB-11)
- [ ] Rehearsal on production-shaped data recorded: duration, locks, down-path (MIG-6)
- [ ] Runbook entry written (MIG-7)

## Validation
COMMAND evidence: `alembic upgrade head` and `alembic downgrade -1` clean on
the production-shaped copy, with timing and lock observations captured;
verification queries for row counts/invariants after each phase.

## Failure modes
- Deploy N runs against schema N-1 during rollout → MIG-3 was skipped;
  every migration must be compatible one release in both directions.
- Backfill locks the table → batching missing; kill, batch, resume (the
  idempotence requirement is why resume works).
- `CONCURRENTLY` index left INVALID after a failure → drop and re-create;
  detection query belongs in the runbook's post-checks.
- Downgrade destroys data written meanwhile → the down-path was never
  rehearsed against post-upgrade writes; rehearse both directions.

## Review
Judgment checks: enumerate the code versions live during each phase — does
every pair (code, schema) actually run? Is the backfill's WHERE clause the
idempotence key? Would you run this at peak traffic; if not, what makes it
off-peak-only and is that in the runbook?
