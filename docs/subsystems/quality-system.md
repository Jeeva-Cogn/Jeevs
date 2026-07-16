# Quality System

**Package:** `jeevs/quality/` · **Boot position:** 15th (last) — it judges
everything below it.

## Purpose

The quality system is the OS's output boundary: named **gates** that a
deliverable must pass before a step counts as done (`StepSpec.gate`) and
before anything reaches the user (the `PRE_SUBMIT` hook point). Gates apply
*judgment* over *facts* established by the verification system — a gate
never gathers its own evidence, and verification never blocks on its own.
Together they encode the platform's standing quality bar: production-grade
output is a property the system enforces, not a tone the model adopts.

## The model

- **`Criterion`** (protocol) — one deterministic check inside a gate:
  `evaluate(verification_results) -> findings`.
- **`Finding`** — one criterion's judgment: severity, message, and where
  (`file:line` or artifact reference).
- **`Severity`** — `INFO` (observation, never blocks) < `WARNING` (should
  fix) < `ERROR` (defect) < `CRITICAL` (unacceptable: security issue, data
  loss risk — always blocks).
- **`GateReport`** — all findings plus the pass/fail verdict under the
  configured `blocking_severity` (default `error`; set `warning` for a
  stricter posture).

## Blocking semantics

Findings at or above `blocking_severity` fail the gate; lower severities are
reported but do not block. A blocked deliverable goes **back to the
producing step with the full report attached** — the workflow engine feeds
the findings into the retry's context, so quality failure is actionable
feedback, not a dead end. A step that cannot satisfy its gate within its
retries fails the run honestly rather than shipping around the gate.

## The reference gates

Shipped for the target stacks (criteria implemented in Phase 3; the names
are contract now because `StepSpec.gate` references them):

| Gate | Applied to | Blocking criteria (at default severity) |
|---|---|---|
| `code-change` | any code deliverable | test evidence present and passing; lint (`ruff`) and type (`mypy`) evidence clean; **no unverified claims** (every claim's result `is_backed`); no `CRITICAL` security findings |
| `api-endpoint` | FastAPI endpoints | HTTP probe evidence for each declared route; response schema validates; error paths return structured errors |
| `mobile-build` | Android / Flutter deliverables | `BUILD` evidence for the declared target (`flutter build` / Gradle); test evidence for changed modules |
| `document` | written deliverables | required structure present; factual claims carry evidence or explicit sourcing |

The **no-unverified-claims** criterion is the keystone: combined with
`quality.require_verification_evidence: true`, it makes "the model said it
works" structurally insufficient anywhere in the OS — an inconclusive or
evidence-free pass fails `code-change` at `ERROR`.

## Determinism, and the exception for judgment

Criteria must be deterministic given the same verification results: two
evaluations of the same evidence must agree, or gate outcomes become noise
that everyone learns to ignore. Model-based judgment (review-style criteria
— "is this change consistent with the codebase's idioms?") is permitted
under two constraints: it is pinned to a written rubric, and it runs
*through the verification system* so its output is itself recorded evidence
(a `TEST_REPORT`-style artifact) that the criterion then evaluates
deterministically.

## Registry and resolution

Gates register by unique name in the `GateRegistry`; the workflow engine
resolves `StepSpec.gate` there, and an unknown gate name is a loud error at
resolution — a spec referencing a gate that was never registered is a
planning bug, not a skippable check. Plugins may register additional gates;
they may not modify or replace registered ones.

## Observability

Every evaluation emits `quality.gate.passed` / `.failed`;
`quality.gate_failures.total{gate=...}` is a first-order quality-drift
signal (a gate that suddenly fails constantly means the bar moved or the
work degraded — either way, look). Gate reports land in episodic memory, so
consolidation can correlate failure patterns with approaches — feeding the
learning loop that ends in better skills.

## Phase roadmap

Phase 1: severities, criteria/gate/report contracts, registry, blocking
semantics, reference gate names. Phase 3: criterion implementations for the
four reference gates, `PRE_SUBMIT` wiring, and rubric-based review criteria
for the target stacks.
