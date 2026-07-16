# Relational Schema Design

## Purpose
Design PostgreSQL schemas more carefully than the code around them — data
outlives code. The output is a settled target design that migrations
implement and queries are optimized against.

## Scope
In: tables, columns, types, constraints, relationships, delete policy, PII
classification, index *candidates* implied by stated access patterns.
Out: migration authoring (schema-migration), query tuning
(query-optimization), operational concerns (database-operations).

## Standards
Binding rules: DB-1..4, DB-12 (`knowledge/standards/database-standards.md`);
SEC-9 PII minimization (`knowledge/standards/security-standards.md`);
naming: snake_case, plural tables (NAME table,
`knowledge/standards/naming-standards.md`); storage-engine changes are Type 1
(`knowledge/dna/decision-framework.md`).

## Patterns
- **Column basics on every table** (DB-2): surrogate key (`bigint generated
  always as identity` or `uuid`), `created_at`/`updated_at timestamptz not
  null`, money as integer minor units or `numeric` — never float.
- **Constraints in the database** (DB-3): `not null` by default; real,
  indexed foreign keys; uniqueness by unique constraint; closed sets via
  `check` constraints or lookup tables mirrored (not replaced) by app enums.
- **Delete policy per table, recorded** (DB-4): soft delete gets
  `deleted_at timestamptz` plus a partial index excluding deleted rows and a
  default-filtered access path; user-erasable data is hard-delete by design.
- **PII columns classified at design time** (DB-12/SEC-9): mark each column
  none/internal/pii; pii columns get the erasure path stated in the design.
- **Type honesty**: `timestamptz` always (never naive); `text` over
  `varchar(n)` unless the limit is a domain rule (then `check`); `jsonb`
  only for genuinely schema-less payloads, with the decision recorded.

## Anti-patterns
- Nullable-by-omission — nullability is a decision with a reason.
- Application-side uniqueness ("check then insert") — loses every race.
- Polymorphic FKs (`owner_type` + `owner_id`) without database enforcement.
- `jsonb` as a schema-avoidance mechanism for data you query by field.
- Enum columns as free text with values enforced only in code.

## Templates
Design document shape per table:
```sql
-- invoices: one row per issued invoice. Delete policy: soft (auditable).
create table invoices (
    invoice_id   bigint generated always as identity primary key,
    customer_id  bigint not null references customers (customer_id),
    status       text not null check (status in ('draft','issued','paid','void')),
    amount_minor bigint not null check (amount_minor >= 0),
    currency     char(3) not null,
    issued_at    timestamptz,
    created_at   timestamptz not null default now(),
    updated_at   timestamptz not null default now(),
    deleted_at   timestamptz
);
create index invoices_customer_id_idx on invoices (customer_id);
-- PII: none. Access patterns: by customer (indexed), by status+issued_at (add
-- composite index when the query lands — see query-optimization).
```

## Checklist
- [ ] Every table states purpose, key, timestamps, delete policy (DB-1/2/4)
- [ ] Every FK exists and is indexed (DB-3)
- [ ] Closed sets constrained in the database
- [ ] PII inventory complete with erasure paths (DB-12)
- [ ] Access patterns stated; index candidates named for them
- [ ] No float money, no naive timestamps anywhere
- [ ] DDL applies cleanly to an empty database

## Validation
Apply the design DDL to a scratch database and capture the clean run as
COMMAND evidence. Insert-and-violate tests for each constraint class (null,
FK, check, unique) prove the database, not the app, enforces them.

## Review
Judgment checks: does the model bend under the *stated* access patterns
(row-count math at declared volumes)? Are relationships real domain facts or
implementation convenience? What breaks when tomorrow's feature adds a
second currency, tenant, or state — is the design extensible without
rewrite (expand-migrate-contract feasible)?

## Failure modes
- Schema designed from the API shape → coupling that makes both unchangeable;
  design from the domain, map at the data-access layer.
- Constraint added "later" → the invalid rows already exist; every deferred
  constraint becomes a data migration (MIG-2) plus a cleanup project.
- Soft delete without the default-filtered path → deleted data leaks into
  every query someone forgot to filter (DB-4).
- Missing FK index → the JOIN and the cascade both table-scan at volume.
