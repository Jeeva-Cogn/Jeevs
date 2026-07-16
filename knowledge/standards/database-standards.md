---
domain: production
authority: 0.9
---

# Database Standards

Rules for schema design, data access, and operational data safety, for any
store a Jeevs system owns. House defaults: **PostgreSQL** for relational
work, **SQLite** for embedded/local state (the OS's own choice), with
**SQLAlchemy + Alembic** in Python services. Rule ids: `DB-n`.
Schema *change* rules live in `migration-standards.md`; these are the
steady-state rules.

## Schema design

- **DB-1 — The schema is designed, recorded, and owned** like the API it
  is (data outlives code): every table states its purpose; every schema
  change is a migration (MIG-1); the ERD or schema doc lives with the
  service and updates with the change.
- **DB-2 — Non-negotiable column basics:** every table has a surrogate
  primary key; `created_at`/`updated_at` as **UTC** `timestamptz`
  (application-set or trigger-set, but *one* of them consistently); no
  timezone-naive timestamps anywhere; money as integer minor units or
  `numeric` — never floats.
- **DB-3 — Constraints live in the database:** NOT NULL by default
  (nullability is a decision, not an omission), foreign keys real and
  indexed, uniqueness enforced by unique constraints/indexes — never by
  application-side "check first" (it loses every race). Closed sets use
  CHECK constraints or lookup tables; application enums mirror, not
  replace, them.
- **DB-4 — Soft vs. hard delete is decided per table and recorded.**
  Soft-deleted rows (`deleted_at`) must be excluded by a default query
  path, not by every developer remembering. User-requested erasure is
  always hard delete (the memory engine's `forget` rule, generalized).

## Access

- **DB-5 — Parameters, never interpolation.** SQL is composed with bound
  parameters exclusively — an f-string/`%` interpolated query is a
  CRITICAL finding (SEC-5) even when today's inputs are "trusted".
- **DB-6 — Transactions are explicit and unit-of-work-shaped:** one
  request/step = one transaction, opened and closed at the service
  boundary (the `yield`-dependency in FastAPI, API-9), committed on
  success, rolled back on any exception. No autocommit drift, no
  transactions held across user think-time or external calls.
- **DB-7 — The N+1 shape is hunted at review:** list endpoints and loops
  that query per-row use joins/`selectinload`-style batching instead. Lazy
  loading in async contexts is configured off — implicit IO at attribute
  access is how "it worked in dev" dies in production (PERF-4).
- **DB-8 — Every index exists for a named query, and hot queries have
  their plan checked** (`EXPLAIN` evidence attached when a PERF budget is
  at stake). Unindexed foreign keys and un-owned indexes ("someone added it
  once") both fail review. Pagination per API-10 is index-backed.
- **DB-9 — Connections are pooled, sized deliberately, and bounded:** pool
  size chosen against the database's real connection limit and the worker
  count, acquisition timeouts set, and no connection checkout outlives its
  unit of work.

## Operations

- **DB-10 — Backups exist when restore is *proven*:** automated backups
  for every production store, with a restore rehearsal (to a scratch
  target) on a schedule — an untested backup is a hope (Article I applied
  to ops). Retention matches the data's stated policy.
- **DB-11 — Destructive operations in production** (DROP, TRUNCATE, bulk
  DELETE/UPDATE without a reviewed script) are CRITICAL-risk actions:
  escalation, a named rollback, and a row-count sanity check before
  commit. `WHERE`-less UPDATE/DELETE never leaves a review alive.
- **DB-12 — Data classification drives placement:** secrets never in the
  database in plaintext (SEC-2); PII columns inventoried and minimized
  (SEC-8); logs and analytics get ids, not payloads.
