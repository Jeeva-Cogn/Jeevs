# Skill System

**Package:** `jeevs/skills/` · **Boot position:** 11th — before plugins
(which may reference skills) and workflow (which executes them).

## Purpose

A skill is **how the OS does a recurring kind of work**: a versioned,
reviewed procedure with declared inputs, a declared deliverable, and the
quality gate its result must pass. Skills are the difference between an
assistant that re-derives its method every time and a platform whose methods
improve monotonically: a proven procedure is written down once, versioned,
measured, and reused.

Skills versus plugins, precisely: **plugins add capability (code); skills add
methodology (procedure).** A "deploy FastAPI service" *skill* describes the
procedure and its checks; it may *use* tools a deployment *plugin* provides.

## Anatomy of a skill

A directory under a configured skill root (`extensions.skill_dirs`, default
`skills/`):

```
skills/fastapi-release/
├── skill.yaml         # manifest — validated against SkillManifest
└── instructions.md    # the procedure, written for the model executing it
```

The manifest declares: `id`, `name`, semver `version`, a one-paragraph
`description` of **when to use it** (this is what selection matches
against), the `domain` (one of the knowledge domains — the target stacks),
the `task_class` for routing, typed `inputs`, `produces` (what a successful
run delivers), and the `gate` the deliverable must pass.

`instructions.md` is the procedure body: steps, decision points, the checks
that must be run, the failure modes to watch for. It is written *for the
executing model* — imperative, concrete, with the verification commands
spelled out — because at execution time it becomes pinned context for a
workflow whose steps follow it.

## Execution model

Invoking a skill instantiates a workflow: inputs are bound, the instruction
body enters context as `PINNED` items, steps route by the skill's
`task_class`, and the deliverable faces the skill's declared gate. A skill
therefore inherits every OS guarantee — budgets, governance, verification —
for free; there is no separate "skill runtime" to secure.

## Lifecycle and the memory pipeline

```
DRAFT → ACTIVE → DEPRECATED
```

- **DRAFT** — proposed and unreviewed. The key source: memory consolidation
  finds a procedural-memory record that keeps succeeding and drafts a skill
  from it. The OS *proposes*; a human reviews and activates. Automatic
  self-modification of methodology is deliberately excluded.
- **ACTIVE** — reviewed, invocable, selected for matching work.
- **DEPRECATED** — kept for audit and to explain historical runs; never
  offered for new work. Supersession is by a new version, not in-place edit.

## Effectiveness feedback

Every invocation reports its outcome into the skill's record (`invocations`,
`successes` → `success_rate`). The metrics system publishes
`extension.skill_success.ratio` per skill; a degrading rate flags the skill
for revision — methods rot as stacks evolve, and the OS notices numerically
instead of anecdotally. Outcomes also flow back to procedural memory, closing
the loop: memory proposes skills, skills generate outcomes, outcomes refine
memory.

## Design rules

1. **A skill must say when *not* to use it.** Scope boundaries in the
   description prevent the classic failure of over-general procedures.
2. **Instructions include verification.** A procedure without its checks is
   a hope, not a method; the gate field is mandatory in review for any skill
   whose deliverable is code or a running system.
3. **Skills are stack-specific on purpose.** The first-party set targets
   this installation's domains — web, Android, Flutter, Python/FastAPI, AI
   integration, production operations — rather than aiming for generic
   "software" procedures that fit nothing well.
4. **Version like code.** Semver, reviewed diffs, deprecation — the skill
   library is engineering methodology under version control.

## Phase roadmap

Phase 1: manifest schema, lifecycle, effectiveness model. Phase 2: Prime
selects skills during planning; specialists execute them. Phase 3: the
registry/loader, the consolidation → draft pipeline, and the first-party
skill library for the target stacks.
