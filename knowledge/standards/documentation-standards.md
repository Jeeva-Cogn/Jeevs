---
domain: software-engineering
authority: 0.9
---

# Documentation Standards

Documentation is part of the deliverable, not an aftertask. The reference
quality gate for written deliverables is `document`. Rule ids: `DOC-n`.

## What must exist

- **DOC-1 — The four-question README** (REPO-1: what/run/test/deploy) per
  repository, plus a purpose line per package/module in its docstring or
  local README. The test for "enough": a competent stranger is productive
  without a call.
- **DOC-2 — Decision records for every Type 1 decision**
  (`docs/decisions/`, format per the decision framework). Missing ADRs are
  the most expensive missing docs — they cause re-litigation, not just
  confusion.
- **DOC-3 — Contracts documented at the contract:** docstrings on public
  API stating what/args-that-aren't-obvious/raises/invariants (PY-13);
  OpenAPI as the *generated truth* for HTTP (API-4 — never a hand-written
  parallel spec that can drift); schema docs with the schema (DB-1).
- **DOC-4 — Runbooks for anything operated:** deploy, rollback, restore,
  rotate — each a numbered procedure with verification steps, tested by
  someone following it cold (MIG/REL rules generate most of these).

## How it's written

- **DOC-5 — Docs live with the code they describe** and update *in the
  same change* that changes the behavior — a PR that changes behavior with
  stale docs is incomplete (review-blocking, REV-6). Distance breeds
  drift: prefer docstrings > in-repo docs > wikis > anything external.
- **DOC-6 — No aspirational present tense.** What exists is described as
  existing; what's planned is labeled with its phase/ticket. A doc
  describing intended behavior as current is a *lie with a long shelf
  life* — the `document` gate's claim-evidence criterion exists for this.
- **DOC-7 — Write for the reader's task, front-load the answer:** lead
  with what the reader came for (the command, the decision, the contract),
  then context for those who need it. Reference pages enumerate; guides
  narrate; a document trying to be both fails at both.
- **DOC-8 — Examples are tested or they're fiction.** Code samples in docs
  are exercised (doctest, example tests, or CI-run snippets) or clearly
  marked illustrative. A copy-pasteable example that doesn't run costs
  more trust than no example.
- **DOC-9 — Diagrams are text** (Mermaid or ASCII, in-repo, diffable) —
  a binary diagram export can't be reviewed or merged. One diagram per
  idea; a diagram needing a legend for its legend is prose in disguise.

## Hygiene

- **DOC-10 — Stale docs are deleted or fixed on contact** (DNA: leave it
  better; delete without sentiment). An outdated doc is worse than a
  missing one — the missing one at least sends the reader to the code.
  Superseded docs get a pointer to their successor, not a slow death as a
  trap.
- **DOC-11 — Docs are cited, not duplicated.** One home per fact; other
  documents link to it. Every copy is a future contradiction — the same
  single-source rule the config system applies to tunables.
