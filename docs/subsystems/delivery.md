# Delivery — Prime as an autonomous software engineering lead

**Package:** `jeevs/delivery/` · **Position:** above Prime — delivery
consumes Prime's public API; Prime is unchanged by it.

## Purpose

The delivery layer turns a high-level product request — *"Prime, build a
modern Todo application"* — into a delivered project by running the whole
software lifecycle over the existing runtime:

```
intake → requirements (PRD) → architecture (designed, reviewed by Prime,
revised until approved) → planning (compiled to a Prime objective over the
organization's specialists) → implementation (Prime.handle: governance,
budgets, routing, verification, gates) → self-review (lint / tests /
security / docs against the real workspace, fix rounds through Prime) →
documentation & packaging → sign-off
```

It is composition, not replacement: the director owns no execution path of
its own. Implementation and every fix round go through `Prime.handle()`
unchanged; specialists remain the only writers of code; Prime's conduct
rules, escalations, budgets, and reporting all apply.

## Component map

| Component | Module | Job |
|---|---|---|
| `ProductRequest` / `ProductRequirements` | `requirements.py` | The intake and the PRD: requirements with stable ids, acceptance criteria, technical requirements, constraints, assumptions, risk assessment. Lossless JSON round-trip for checkpoints and artifacts. |
| `RequirementsAnalyst` | `requirements.py` | The judgment seam (same discipline as Prime's Advisor). `StructuredRequirementsAnalyst` is the deterministic floor: PRD strictly from declared structure, clarification questions otherwise. `CognitiveRequirementsAnalyst` is model-backed through the frozen cognition seam; output is parsed strictly and never patched into shape. |
| `Architect` | `architecture.py` | Produces the `ArchitectureDesign`: system design, modules (with requirement coverage), API contracts, database schema, folder structure, deployment plan; the mermaid module diagram is generated from the declared modules. `ConventionArchitect` derives a documented layered convention deterministically (and discloses the derivation in the design notes); `CognitiveArchitect` is model-backed. |
| `ArchitectureReviewer` | `architecture.py` | Prime's pre-implementation design review: requirement coverage, dependency integrity (unknown modules, cycles), folder/deployment/schema presence. Blocking findings send the design back as feedback; a design that cannot pass review fails the delivery honestly. |
| `DeliveryPlanner` + `LaneRoster` | `planning.py` | Compiles PRD + approved design into a Prime `Objective`: one item per module addressed (via `work_item_for`) to the organization specialist the roster maps for its lane, plus assurance items every delivery gets — security review, test suite, documentation, final code review. Acceptance criteria become Prime's success criteria. Failed self-reviews compile to fix objectives the same way. |
| `ProjectWorkspace` | `workspace.py` | Durable per-project ground truth: `src/`, `artifacts/`, `logs/`, numbered immutable `checkpoints/`, an append-only `timeline.jsonl`, `context.json`. Paths are confined to the workspace; git commits are honest best-effort (real hash or a logged skip, never a pretended commit). |
| `ReviewBoard` + runners | `review.py` | Self-review over the real workspace. Every `ReviewResult` carries `executed`; kinds with no runner are reported as *not reviewed*, never as passed. Hermetic floors ship in-tree (`PythonSyntaxLintRunner`, `StaticSecurityScanRunner` with named patterns, `DocumentationPresenceRunner`); `CommandReviewRunner` runs a real command and its verdict is the real exit code. |
| `ProgressReporter` | `progress.py` | Live narration ("Planning…", "Backend…", "Testing…", "Completed."): phase transitions from the director plus `workflow.step.started` events from Prime's real bus, translated to lane labels. It narrates only what actually happened. |
| `assemble_deliverables` | `deliverables.py` | README (a specialist-written `src/README.md` is kept), ARCHITECTURE.md (with diagram and requirement traceability), API.md, DEPLOYMENT.md, TEST_REPORT.md, RELEASE_NOTES.md — rendered from recorded state only, regenerable from the workspace artifacts. |
| `DeliveryDirector` | `director.py` | The lifecycle state machine, checkpointing after every phase; `resume()` continues from the first phase without a checkpoint. Grants `DeliverySignOff` only on enumerated, verifiable checks. |

## Honesty contract

The delivery layer inherits the OS rule — nothing is fabricated — and makes
it structural:

- **Requirements and designs are never guessed.** They come from declared
  structure (deterministic implementations) or a real model through the
  frozen cognition seam; malformed model output raises, and genuine
  ambiguity returns clarification questions as a terminal
  `NEEDS_CLARIFICATION` report.
- **Reviews report only what executed.** `executed=False` never passes;
  unregistered review kinds appear as *not reviewed* in TEST_REPORT.md and
  the sign-off.
- **Every terminal state reports.** Clarifications, an unapprovable
  architecture, a failed directive, and fix rounds exhausted all produce a
  `DeliveryReport` with the recorded reason — the delivery never goes
  silent and never claims completion it cannot evidence.
- **The sign-off is earned.** `DeliverySignOff.signed` requires: every
  directive completed with verified success criteria, every executed
  review passing, all deliverable documents present on disk, and a
  non-empty source tree — and the checks it stood on are enumerated in the
  report.

## Wiring

Production wiring uses the real organization
(`jeevs.platform.assembly.bind_governed_organization` + a provider-backed
`CognitionProvider`) so the 35 catalog specialists implement the steps.
Tests and the keyless demo put scripted executors at the same seam. Either
way the director is constructed the same:

```python
director = DeliveryDirector(
    prime=prime, services=services,
    planner=DeliveryPlanner(load_organization()),
    analyst=CognitiveRequirementsAnalyst(provider),   # or Structured…
    architect=CognitiveArchitect(provider),           # or ConventionArchitect()
    board=ReviewBoard((PythonSyntaxLintRunner(), StaticSecurityScanRunner(),
                       DocumentationPresenceRunner(),
                       CommandReviewRunner(ReviewKind.TESTS,
                                           (sys.executable, "-m", "pytest")))),
    workspace_root=Path("~/.jeevs/projects").expanduser(),
    progress=ProgressReporter(print),
)
report = await director.deliver(ProductRequest("build a modern Todo application"))
```

Known limits, stated plainly: resume is phase-granular (an interrupted
phase re-runs from its start); Prime's operator surface still applies, so a
plan exceeding the auto-approve ceiling parks in an escalation awaiting the
operator; and the hermetic review runners are floors, not replacements for
real linters, test runs, and SAST — attach those with
`CommandReviewRunner`.

Demo: `python -m examples.delivery_todo`. Tests: `tests/delivery/`.
