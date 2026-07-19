# Proving run #1 — Expense Tracker

**Request:** "Prime, build an Expense Tracker."
**Outcome:** COMPLETED, signed off. Reproduce with
`python -m validation.run_expense_tracker`; the full evidence workspace is
committed at `validation/projects/expense-tracker/`.

## Engineering report (recorded state)

- Pipeline: requirements → architecture (approved by Prime's review on
  attempt 1) → planning (8 work items over 8 organization specialists) →
  implementation through `Prime.handle()` (1 directive, all steps
  succeeded, success criteria verified) → self-review → packaging →
  sign-off. Six phase checkpoints recorded; timeline complete.
- Fix rounds: **0** — every review passed on the first pass.
- Sign-off checks (all held): 1/1 directives completed with verified
  criteria; reviews passed (architecture, documentation, lint, security,
  tests); performance disclosed as *not reviewed* (no runner registered);
  6 deliverable documents present; 14 source files in `src/`.

## Verification — every gate genuinely executed

| Gate | How it ran | Result |
|---|---|---|
| Requirements coverage | design review + quality dimension | 100% (R1–R4, T1–T3 all covered) |
| Architecture review | Prime's deterministic reviewer | approved, attempt 1 |
| Code review | final review step + syntax lint over 6 files | passed |
| Security review | named-pattern scan over 6 files + threat model artifact | 0 findings |
| **Testing** | **real `pytest` run inside the workspace** (`python -m pytest tests -q` → exit 0) | **6/6 tests passed** |
| UI check | `LocalHtmlBrowser` drove `web/index.html` (title + entry form) | 0 problems |
| Documentation review | presence/length check + README/API/DEPLOYMENT docs | passed |
| Deployment validation | deployment plan in ARCHITECTURE/DEPLOYMENT.md; local install verified by the independent re-run below | recorded |

Independent post-delivery verification (outside the pipeline): the
committed workspace's suite re-runs green (`6 passed`), and the CLI works
end to end — recording an expense and reporting `OVER BUDGET by 999c`
against a 4000c budget.

## Benchmark report and trend

| Metric | todo-app (demo, prior project) | expense-tracker (this run) |
|---|---|---|
| Outcome | completed | completed |
| Wall time | 0.28 s | 1.16 s (real pytest subprocess included) |
| Tokens recorded | 2,400 | 12,000 |
| Directives / fix rounds | 1 / 0 | 1 / 0 |
| Reviews executed | 3 (lint, security, docs) | **5 (+ real tests, + page check)** |
| Quality confidence | 85.7 (coverage 0.857) | 85.7 (coverage 0.857) |

Trend reading: the second project executed **two more review gates**
(real test execution and browser page checks) at the same confidence —
the evidence base widened without quality loss. The remaining unmeasured
dimension in both runs is *performance*; registering a performance runner
is the single highest-leverage confidence improvement (also flagged by the
learning system below).

## Self-validation reports (committed under `validation/projects/expense-tracker/learning/`)

- **Engineering Improvement Report**: one finding — the `performance`
  dimension was unmeasured; recommendation: register a performance runner.
- **Prompt Improvement Report**: no findings (zero fix rounds — nothing
  observed warrants a change; an empty report is an honest report).
- **Architecture Improvement Report**: no findings (approved first
  attempt, full requirement coverage).
- **Specialist performance**: 8/8 steps succeeded on attempt 1
  (per-step record in `artifacts/report-*.md`).
- **Cost report**: 12,000 tokens recorded across the directive
  (per-model split in the engineering report; no paid API was used —
  no model key exists in this environment).
- **Time report**: 1.16 s wall; the dominant cost was the real pytest
  subprocess.
- **Risk report**: carried from the threat model — plaintext local JSON
  store is by design for a single-user tool; keep the store out of shared
  directories. No blocking findings.
- **Lessons / recommendations (operator approval required, nothing
  auto-applied)**: (1) add a performance review runner; (2) supply a model
  API key so cognition-backed specialists replace operator-authored
  artifacts at the same seam; (3) proceed to proving run #2 (CareerOS).

## Honesty statement

No model API key exists in this environment (see
`docs/validation/platform-audit.md`), so the specialist artifacts were
operator-authored and injected at the executor seam — the exact seam
model-backed specialists use. The pipeline extended no trust to that code:
it compiled it, scanned it, ran its tests in a subprocess, drove its web
page, scored it, and signed off on the enumerated evidence above. With a
provider key configured, authorship changes; verification does not.
