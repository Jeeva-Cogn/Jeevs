# Git Workflow

## Purpose
Operate version control to the house standards: branches that become one
PR, commits that bisect cleanly, honest messages, immutable shared history,
and conflicts resolved by understanding — the audit trail as a first-class
artifact.

## Scope
In: branching, commit crafting, PR preparation, history hygiene, conflict
resolution, tag discipline, history archaeology.
Out: CI on the PR (pipeline-engineering), review content (REV standards),
release tagging process (release-orchestration executes GIT-10).

## Standards
Binding rules: GIT-1..11 (`knowledge/standards/git-standards.md`);
Constitution Articles III and XI; REV-7/8 PR sizing and priming
(`knowledge/standards/review-standards.md`). Under governance, push to a
shared remote is HIGH risk; shared-history rewrites are CRITICAL.

## Patterns
- **Branch = one future PR** (GIT-4/5): `<type>/<kebab-summary>` off the
  latest default; short-lived by design — if it's aging, it's too big
  (REV-7) or stalled (say so).
- **Commit as a reviewable unit** (GIT-1/2): builds and passes tests
  alone; message `type: imperative summary ≤72` + a body whenever *why*
  isn't obvious from the diff. Squash the WIP noise before review — the
  landed history is what someone will bisect.
- **Honest messages** (GIT-3): a workaround says workaround and links the
  root-cause issue; `fix:` means fixed. The message is audit-trail, not
  advertising.
- **Rebase private, merge public** (GIT-6/7): rebase/amend/force-push
  freely on your unshared branch; the moment it's under review or fetched,
  history is append-only — updates by new commits, `--force-with-lease`
  only with recorded agreement in the PR.
- **Conflicts resolved by understanding** (GIT-9): read both sides'
  intent, reconcile, re-run the tests both sides carried; a non-trivial
  reconciliation gets a note in the PR. "Take mine" is not a strategy.
- **Prime the review** (REV-8): the PR description states what, why, how
  verified, and where the reviewer should worry — before asking for eyes.
- **History as the first search engine** (GIT-11): `git log -S`/`-L`,
  `blame`, `bisect run` with the reproducing test — consult the record
  before re-deciding; write commits so the next archaeologist wins too.

## Anti-patterns
- Mixed-concern commits ("fix bug + reformat + rename") — unbisectable,
  unreviewable (GIT-1).
- `git add .` without reviewing the staged diff — how secrets and debug
  code land (Article II's most common door).
- Force-pushing over a reviewer's pulled state (GIT-6).
- Long-lived integration branches — trunk + short branches + flags
  (GIT-5, REL-6).
- Resolving conflicts by accepting one side wholesale, tests unrun.
- Merge commits from `pull` noise inside a feature branch — set
  `pull.rebase=true` for branch work.

## Templates
```
feat: add cursor pagination to invoice listing

List endpoints returned unbounded result sets (API-10 violation found
in review). Adds limit+cursor per the contract, with a max limit of 100
enforced server-side.

Refs: JEEVS-218, contract v1.3
```
Pre-push self-check: `git diff origin/main...HEAD --stat` (scope sane?),
staged-diff read end to end, suite green locally, no path in the diff you
can't explain.

## Checklist
- [ ] Branch named `<type>/<summary>`, cut from latest default
- [ ] Each commit builds + tests green alone; messages per GIT-2/3
- [ ] WIP squashed before review; landed history is deliberate
- [ ] No rewrite of anything fetched/under review (GIT-6)
- [ ] Conflict resolutions tested; non-trivial ones noted in the PR
- [ ] PR description primes the review (what/why/verified/worry-here)
- [ ] Staged diff read before every commit; no unexplained paths

## Validation
COMMAND evidence: the branch's commits each pass the suite (`git rebase
--exec 'make check'` on the private branch is the mechanical proof where
warranted); the PR description contains the four priming elements; push
performed through the governed path with its approval.

## Review
Judgment checks: read the landed history as a stranger — does each commit
narrate one decision? Could you bisect this branch against a regression?
Does any message claim more than the diff delivers (GIT-3)?

## Failure modes
- Secret committed → it is leaked: rotate first, then clean history
  (REPO-5); the pre-push staged-diff read is the prevention.
- "Resolved" conflict reintroduces a fixed bug → the deleted side carried
  the fix; GIT-9's understand-both-sides rule plus re-running both sides'
  tests.
- Bisect lands on a 4k-line mixed commit → the cost of GIT-1 violations,
  paid at the worst time; the discipline is for future-you.
- Diverged long-running branch, merge hell → the branch outlived its PR;
  split scope, land incrementally (MIG-10 shape).
