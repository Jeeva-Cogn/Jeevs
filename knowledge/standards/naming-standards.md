---
domain: software-engineering
authority: 0.9
---

# Naming Standards

Names are the highest-leverage documentation in a system — read at every
call site, forever. Rule ids: `NAME-n`.

## Universal rules

- **NAME-1 — A name states what the thing *is* or *does*, in domain
  vocabulary, without abbreviation.** `remaining_budget`, not `rem_bdg`;
  `TokenLedger`, not `TknMgr`. Sanctioned exceptions: universal initialisms
  (`id`, `url`, `http`, `api`, `db`) and idiomatic loop/lambda locals
  (`i`, `k`, `v`) within a few lines of their birth.

- **NAME-2 — One concept, one name, everywhere.** If the domain calls it a
  *budget*, it is `budget` in code, schema, API, docs, and UI — never
  `quota` in one layer and `allowance` in another. The project's domain
  vocabulary is recorded (glossary in the README or docs) and new names are
  checked against it.

- **NAME-3 — Precision beats brevity; scope buys brevity.** A
  module-level function earns a full sentence-noun
  (`assemble_context_for_step`); a local three lines from its use can be
  `ctx`. The wider the scope, the more the name must carry.

- **NAME-4 — Booleans read as assertions:** `is_`, `has_`, `can_`,
  `should_`, `was_` (`is_backed`, `allow_fallback`). Never negated names
  (`not_ready`, `disable_check` → `ready`, `check_enabled`) — double
  negation at call sites is a bug factory.

- **NAME-5 — Functions are verbs; data is nouns; the verb tells the
  truth.** `get_` is cheap and pure; `fetch_`/`load_` touch IO; `compute_`
  costs; `ensure_` is idempotent; `try_` may fail softly. A `get_user()`
  that makes a network call is misnamed, and the misnomer will cost someone
  an incident.

- **NAME-6 — Renaming is maintenance, not churn.** When a name is
  discovered wrong, rename it *everywhere in the same change* (code, docs,
  schema aliases as needed) or record why not. Names with external
  consumers (API fields, events, metrics) follow the deprecation path
  instead: introduce the new, alias the old, retire on schedule (MIG rules).

## Casing by context

| Context | Convention | Example |
|---|---|---|
| Python modules/functions/vars | `snake_case` | `token_ledger.py`, `open_budget` |
| Python classes / Dart classes | `PascalCase` | `WorkflowRun` |
| Python constants | `UPPER_SNAKE` | `DEFAULT_PROFILES` |
| Dart files | `snake_case.dart` | `invoice_repository.dart` |
| Dart members/functions | `lowerCamelCase` | `fetchInvoices` |
| SQL tables/columns | `snake_case`, tables plural | `memory_records.created_at` |
| REST paths | `kebab-case`, nouns, plural collections | `/api/v1/token-budgets` |
| JSON fields | `snake_case` (match the Python edge) | `"correlation_id"` |
| Env vars | `UPPER_SNAKE`, app-prefixed | `JEEVS_TOKENS__SESSION_BUDGET` |
| Events | dotted `subsystem.noun.verb-past` | `workflow.step.completed` |
| Metrics | dotted `subsystem.noun.unit` | `tokens.spent.total` |
| Branches/repos/dirs | `kebab-case` | `fix/ledger-rollup` |

- **NAME-7 — Cross-boundary names are contracts.** An event name, metric
  name, API field, or config key follows its table above *and* the closed-
  catalog discipline of its subsystem: reuse the declared constant, never
  re-type the string.

## Anti-patterns (each is a review finding)

- **NAME-8 — Meaningless carriers:** `data`, `info`, `manager`, `helper`,
  `util`, `misc`, `stuff`, `temp`, `new_`/`_v2` — names that describe
  nothing survive forever. Name the responsibility or merge the code into
  something that has one.
- **NAME-9 — Lying names outrank ugly names as defects.** A
  `validate_input` that also *mutates* input is worse than a clumsy-but-
  true name; fixing the lie (split or rename) is a WARNING-level finding
  minimum.
