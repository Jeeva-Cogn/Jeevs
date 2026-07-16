# Verification System

**Package:** `jeevs/verification/` · **Boot position:** 14th — it judges the
output of the full execution stack.

## Purpose

Model output asserting success is not evidence of success. The verification
system exists to close that gap: every claim a workflow makes — "tests
pass", "the endpoint returns 200", "the APK builds" — must be backed by
`Evidence` captured from an **actual observation** before the quality system
will accept it. This is the single most important discipline in an
autonomous engineering system, encoded as a subsystem: the OS runs the
command, probes the endpoint, checks the artifact, and records what it saw.

## Division of labor with the quality system

Verification establishes **facts** ("pytest exited 0; 42 passed, 0 failed").
Quality gates apply **judgment** over those facts ("coverage below the
threshold — block"). Verification never blocks by itself; it produces the
evidence records that gates consume. Two subsystems because the failure
modes differ: bad fact-gathering is fixed with better verifiers, bad
judgment is fixed with better criteria — and you need to know which one you
have.

## The model

- **`Claim`** — a statement a step wants accepted as true, tied to its run
  and step ids.
- **`Evidence`** — one captured observation: a kind, a `summary` that must
  carry the load-bearing detail (exit code, status code, counts — an auditor
  judges from the record alone), and an `artifact_path` pointing at the full
  capture under `.jeevs/logs/`.
- **`VerificationResult`** — claim + outcome + evidence + verifier.
  `is_backed` is true only for a **pass supported by at least one piece of
  evidence** — a pass with no evidence is treated as unbacked by gates.

## Evidence kinds and the reference verifiers

| Kind | Captures | Reference verifiers (Phase 3, for the target stacks) |
|---|---|---|
| `COMMAND` | exit code + output of a real execution | `pytest`, `ruff`, `mypy` runners |
| `HTTP` | request/response pair | FastAPI endpoint probe (status, schema of the body) |
| `BUILD` | build tool result | `flutter build`, Gradle `assemble`, Docker build |
| `TEST_REPORT` | parsed structured results | JUnit-XML / pytest-json parsing for counts, not just exit codes |
| `FILE` | existence/content/hash of an artifact | artifact-exists checks for generated files |

Plugins add verifiers through the `tools` capability — a deployment plugin
ships the verifier that proves its deploys.

## Honesty rules

1. **`INCONCLUSIVE`, never `PASSED`, when the check could not run.** A
   verifier whose command failed to start, whose environment was missing, or
   whose claim it cannot parse says so. Under the default configuration
   (`quality.require_verification_evidence: true`) an inconclusive result
   fails the consuming gate: **absence of evidence is failure, not
   success.**
2. **Evidence is captured, not narrated.** The artifact under `.jeevs/logs/`
   is the verifier's actual observation (the real command output, the real
   response body) — never a model's description of it.
3. **Unmatched claims are inconclusive.** `VerifierRegistry.verify` returns
   `INCONCLUSIVE` with "no registered verifier" when nothing can check a
   claim — surfacing the coverage gap instead of skipping silently.
4. **Verifiers are honest about scope.** "Tests pass" verified by exit code
   is weaker than by parsed report; the evidence kind and summary make the
   strength visible to the gate.

## Execution context

Verification runs are themselves privileged actions: a command verifier's
subprocess passes `PRE_TOOL_USE` like any tool, is governed, and is charged
(where a model is involved, e.g. rubric-based review evidence) like any
spend. Results emit `verification.check.passed` / `.failed`;
`verification.failures.total` counts toward the quality drift signals.

## Design rules

Beyond honesty: verifiers must be **deterministic in interpretation** (the
same captured output always yields the same outcome) and **side-effect
aware** — a verifier must not mutate the thing it checks (probing a POST
endpoint uses a dedicated test target, not production state).

## Phase roadmap

Phase 1: claim/evidence/result contracts, registry dispatch, honesty
semantics. Phase 3: the reference verifier set above, evidence artifact
storage under `.jeevs/logs/`, and claim-extraction (deriving checkable
claims from step descriptions automatically).
