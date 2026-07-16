# Technical Writing

## Purpose
Write documentation a competent stranger can operate from: the answer
front-loaded, examples that run, no aspirational tense, one home per fact —
the document gate's craft skill.

## Scope
In: READMEs, runbooks, guides, reference pages, ADR hygiene, diagrams-as-
text, doc structure and maintenance.
Out: docstrings' content (the code author's duty, PY-13), the decisions
ADRs record (decision framework), marketing or narrative writing.

## Standards
Binding rules: DOC-1..11 (`knowledge/standards/documentation-standards.md`);
REPO-1 (`knowledge/standards/repository-standards.md`); the `document`
quality gate (`docs/subsystems/quality-system.md`); GIT-2 for the prose in
commits.

## Patterns
- **Front-load the answer** (DOC-7): the command, the decision, or the
  contract in the first screen; context below for those who need it. Test:
  delete everything after the first section — is the reader still
  unblocked?
- **Write to the reader's task, pick one genre**: reference pages
  enumerate (complete, scannable, no narrative); guides narrate (one path,
  working end-to-end); runbooks command (numbered steps, verification per
  step, abort criteria). A document trying two genres fails both.
- **Examples are tested or they're fiction** (DOC-8): every command block
  was executed as written; code samples run under doctest/example-test or
  carry an explicit "illustrative" marker. Copy-paste-fail costs more
  trust than absence.
- **Present tense for what exists, labels for what doesn't** (DOC-6):
  planned behavior carries its phase/ticket; "the service retries
  automatically" is a lie until the retry exists.
- **One home per fact** (DOC-11): the second place a fact appears is a
  link to the first; every copy is a future contradiction.
- **Diagrams as text** (DOC-9): Mermaid/ASCII in the repo, diffable and
  reviewable; one idea per diagram — a diagram needing a legend for its
  legend is prose in disguise.
- **The four-question README** (DOC-1/REPO-1): what this is, how to run
  it, how to test it, how to deploy it (or "not deployable") — answerable
  without a call.

## Anti-patterns
- Wall-of-context introductions before the reader's answer.
- Screenshots of terminals/code — unquotable, undiffable, stale on
  arrival.
- "Simply/just/easy" — if it were, the doc wouldn't exist; the words add
  shame, not clarity.
- Update-later documentation debt — docs change in the same PR as the
  behavior (DOC-5) or the PR is incomplete.
- Duplicating a standard's rules into a local doc "for convenience"
  (DOC-11 — and this skill library's own no-duplication rule).

## Templates
Runbook skeleton (DOC-4):
```markdown
# Restore invoice-db to a scratch target
When: monthly rehearsal, or data-loss incident (then: page DB owner first).
Preconditions: [ ] scratch instance provisioned  [ ] backup id known

1. ... (one action per step)
   Verify: `psql -c "select count(*) from invoices"` ≈ source ±replication
2. ...
Abort: any verification fails -> stop, preserve state, escalate [contact]
Last tested: <date> by <who> — keep this line honest.
```
Doc-review pass (apply to any page): reader named? answer first? examples
run? tense honest? facts single-homed? links live?

## Checklist
- [ ] Reader and their task identified; genre chosen and kept
- [ ] Answer in the first screen
- [ ] Every command/example executed as written
- [ ] No aspirational present tense; plans labeled
- [ ] New facts don't duplicate an existing home; links instead
- [ ] Diagrams in Mermaid/ASCII, one idea each
- [ ] Stale content encountered en route fixed or flagged (DOC-10)

## Validation
COMMAND evidence: documented commands executed successfully as written
(the document gate's claim-evidence criterion); link check clean; for
runbooks, a cold-walk record ("last tested" line updated).

## Review
Judgment checks: hand the doc to its named reader (or simulate one) — where
do they stop and ask a question? Does any sentence describe intent as
behavior? Could the first section alone unblock them?

## Failure modes
- Docs rot silently → DOC-5 (same-PR updates) is the systemic fix; the
  fix-on-contact rule (DOC-10) is the immune response.
- The unread wiki → distance breeds drift; move docs into the repo, next
  to what they describe.
- Runbooks that fail their first real use → the cold-walk test is the
  rehearsal (MIG-6's lesson applied to prose).
- Two pages disagree → single-home the fact, link the loser, and check
  what else forked from the same copy-paste.
