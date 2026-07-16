---
domain: software-engineering
authority: 0.9
---

# Git Standards

Version control rules for all Jeevs work. Rule ids: `GIT-n`. Under the OS
risk model, `git push` to a shared remote is a HIGH-risk (outward-facing)
action; history rewrites on shared branches are CRITICAL.

## Commits

- **GIT-1 — A commit is one coherent change** that builds and passes tests
  on its own. "WIP", "fixes", and mixed-concern commits are squashed before
  review — the history that lands is the history someone will bisect.

- **GIT-2 — Message format:**

  ```
  <type>: <imperative summary ≤ 72 chars>

  <body: what and why — the diff already shows how.
   Wrap at 72. Reference issues/ADRs by id.>
  ```

  Types: `feat`, `fix`, `refactor`, `test`, `docs`, `build`, `perf`,
  `chore`. The summary completes "this commit will …". A body is required
  whenever the summary alone can't explain *why* the change exists.

- **GIT-3 — Honest messages** (DNA §12: honest status). A commit named `fix: race in scheduler` that actually
  papers over a symptom is a defect in the audit trail. Say what it does:
  `fix: serialize scheduler wakeups (workaround, root cause in #142)`.

## Branches

- **GIT-4 — Branch naming:** `<type>/<kebab-summary>` (`feat/invoice-pdf`,
  `fix/token-ledger-rollup`). Agent-created branches keep their assigned
  session prefix. Branches are short-lived: they exist to become one PR.

- **GIT-5 — The default branch is integration, not development.** All work
  happens on branches; the default branch only moves by reviewed merge
  (REPO-3). Long-running "develop" branches are not used — trunk plus
  short branches, with feature flags for incomplete work (REL-6).

- **GIT-6 — Shared history is immutable** (Constitution Article XI). No
  force push, rebase, amend, or reset on any branch another party may have
  fetched — that means the default branch always, and any branch under
  review once pushed, except by explicit agreement recorded in the PR.
  Force-pushing one's own unshared branch is fine and normal.

## Integration

- **GIT-7 — Rebase private, merge public.** Bring a branch up to date by
  rebasing it onto the latest default *before* review or by merge during
  review (reviewer-visible either way); land it with a merge that preserves
  the PR as a unit. Never rebase the shared side.

- **GIT-8 — Nothing lands without a PR** — the PR is the unit of review
  (Article III), the anchor for CI results and gate reports, and the
  permanent record of the change's discussion. Even single-character
  changes ride a PR; the cost is minutes, the exception-culture it prevents
  is unbounded.

- **GIT-9 — Merge conflicts are resolved by understanding, not by picking
  a side.** A conflict resolution is a code change: it gets the same
  scrutiny, and when non-trivial, a note in the PR explaining the
  reconciliation.

## Releases and history

- **GIT-10 — Tags are for releases, annotated, semver-named**
  (`v2.3.1`), created only by the release process (see
  `release-standards.md`) and never moved or deleted once pushed.

- **GIT-11 — History is queried before it is asked.** `git log`, `blame`,
  `bisect`, and the PR record answer "why is this like this" — consult them
  before re-deciding anything, and write commits (GIT-2/3) so they can.
