---
domain: software-engineering
authority: 0.9
---

# Review Standards

Every change is reviewed before it lands (Constitution Article III). These
rules define what review *is* so it stays engineering, not theater. Rule ids:
`REV-n`. Severity vocabulary matches the quality system's
(`INFO < WARNING < ERROR < CRITICAL`); ERROR and above block.

## What review checks, in priority order

- **REV-1 — Correctness first:** does the change do what it claims, and
  what happens on the paths the author didn't demo? Reviewers actively hunt
  the failure modes: empty inputs, concurrent callers, partial failures,
  the second invocation.
- **REV-2 — Claims vs. evidence:** every "works/fixed/faster" claim in the
  description has evidence attached (test run, probe output, measurement).
  Unbacked claims are an ERROR finding (Article I).
- **REV-3 — Tests:** behavior changes carry tests; bug fixes carry the
  regression test that fails without the fix (Article IV). Test *quality*
  is reviewed like code quality — a test that can't fail is a WARNING.
- **REV-4 — Security:** input validation at boundaries, no new secrets
  paths, authz on new endpoints, injection surfaces. Security findings are
  ERROR minimum, CRITICAL when exploitable.
- **REV-5 — Blast radius:** what else can this change break — callers,
  schema, config, published contracts? Breaking changes demand the
  migration/compat story in the same PR.
- **REV-6 — Readability and standards conformance** (naming, structure,
  docs updated) — real findings, but calibrated: style nits that a
  formatter/linter could catch belong in tooling (REPO-6), not review.

## Mechanics

- **REV-7 — Small PRs are a reviewability requirement, not a preference.**
  Target one reviewable idea per PR; ~400 changed lines is the soft
  ceiling. Larger changes are split by the *author* (stacked PRs, feature
  flags), not absorbed by a skimming reviewer. "Too big to review properly"
  is itself a blocking finding.
- **REV-8 — The author primes the review.** The description states what,
  why, how verified, and what the reviewer should worry about. A reviewer
  reverse-engineering intent from the diff is doing the author's job.
- **REV-9 — Findings cite rules, severities, and locations.** "Blocks:
  REV-2 / Article I — claim 'handles retries' has no test or evidence,
  `client.py:88`." Unactionable disapproval ("don't love this") is not a
  finding.
- **REV-10 — Blocking is severity-driven, not mood-driven.** ERROR+
  findings block; WARNING/INFO land as recorded follow-ups or are fixed
  inline, at the author's choice. A reviewer who wants to block must
  produce an ERROR-grade finding.
- **REV-11 — Disagreement resolves by the decision framework.** Standards
  and constitution first; genuine judgment ties go to the tie-breaker
  ladder; Type 1 disagreements escalate with an ADR, not a comment war.
  Neither author nor reviewer "wins" by exhaustion.
- **REV-12 — Scope discipline cuts both ways.** Drive-by rewrites don't
  ride along in unrelated PRs (author side); "while you're here" requests
  for adjacent improvements are follow-ups, not blocks (reviewer side).
  Exception: leaving touched code *worse* than found is in scope to block.

## Agent-era review (Phase 2 forward)

- **REV-13 — Generated code gets the same review as human code — and the
  same is true in reverse.** Review verdicts attach to the *change*, never
  the author's nature. An agent review (e.g. `CODE_REVIEW`-class step)
  satisfies Article III only when its findings are recorded as verification
  evidence and a human owns the merge decision for HIGH/CRITICAL-risk
  changes, per governance.
