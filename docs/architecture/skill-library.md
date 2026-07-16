# The Engineering Skill Library

**Content:** `skills/` (38 skill packages) · **Code:** `jeevs/skills/library.py`
(additive Phase 3A layer on the unmodified Phase 1 skill contract) ·
**Graph:** the generated [`skill-dependency-graph.md`](skill-dependency-graph.md).

## What a skill is — and is not

A skill is a reusable engineering capability: versioned, technology-
specific knowledge with one responsibility. Skills contain **no workflow
logic, no orchestration, no planning, and never execute anything** —
specialists use skills, Prime activates specialists, the OS governs
execution. A skill is the difference between a specialist that re-derives
its method every step and one that opens the book the organization already
wrote.

## Package anatomy (the Phase 1 contract, plus a sidecar)

```
skills/<id>/
├── skill.yaml       # the UNMODIFIED Phase 1 SkillManifest: id, version,
│                    # description (when to use), domain, task_class,
│                    # inputs, produces, gate
├── library.yaml     # Phase 3A sidecar: technologies, requires (skill
│                    # deps + version constraints), prerequisites,
│                    # compatibility matrix, status/superseded_by,
│                    # conflicts_with, upgrade_notes
└── instructions.md  # the knowledge body — ten canonical sections
```

The ten required sections (loader-enforced): **Purpose, Scope, Standards,
Patterns, Anti-patterns, Templates, Checklist, Validation, Review, Failure
modes**. The user-facing field set maps onto the three files: identity/
version/dependencies/prerequisites/compatibility/upgrade notes live in the
YAML pair; every standards category is the Standards *section* — which the
validator requires to **reference** rule ids or knowledge paths, never
restate them. Duplicated guidance is structurally rejected, not merely
discouraged: that is the token-management principle as a validation rule.

## Inheritance

Every skill inherits the DNA, the Constitution, all fifteen standards
rulebooks, governance, and the runtime policies exactly the way specialists
do — through the knowledge system's context assembly, referenced by rule id
in each skill's Standards section. Nothing is copied; a rule cited as
`PY-8` has one home and cannot drift.

## The registry (`SkillLibrary`)

| Capability | Surface |
|---|---|
| Discovery | `find(technology=…, domain=…, task_class=…)`, `all()`, `get(id)` |
| Metadata | `SkillPackage` (manifest + meta + parsed sections) |
| Version tracking | `version_of(id)`; semver in the manifest |
| Dependency resolution | `resolve(ids)` → transitive closure, dependency-ordered |
| Compatibility validation | per-dep constraints at load; technology-range intersection at compose |
| Inheritance rules | Standards-section reference validation (above) |
| Conflict detection | duplicate ids at load; `conflicts_with` anywhere in a composition |
| Upgrade path | `upgrade_path(id)` from recorded notes (+ successor pointer) |
| Deprecation tracking | `SkillState` reuse; `deprecated()` / successors; compositions refuse deprecated members |

Loading is fail-fast and complete: every problem in the tree is reported at
once (`SkillLibraryError.problems`), the same posture as the organization
registry.

## Composition

`compose(ids)` returns a validated `Composition`: the transitive closure in
dependency order, the union of technologies, and the *intersection* of
compatibility ranges (unsatisfiable → `CompositionError`). Deprecated
members and declared conflicts refuse loudly. The mission's examples, as
executed by the test suite:

```mermaid
flowchart TD
    subgraph Backend specialist composition
        FS[fastapi-service-scaffold] --> ACD[api-contract-design]
        FS --> CM[configuration-management]
        FS --> ATD[async-task-discipline]
        AF[auth-flow-implementation] --> FS
        SDA[sqlalchemy-data-access] --> RSD[relational-schema-design]
        TSD[test-suite-design]
    end
```

Requesting `fastapi-service-scaffold + sqlalchemy-data-access +
auth-flow-implementation + test-suite-design` yields the 8-skill closure in
dependency order with a merged compatibility of
`python>=3.11, fastapi>=0.110, sqlalchemy>=2.0, postgresql>=14, …`.

**Organization integration** (contract-clean): every skill id the
Engineering Organization's specialists declare exists active in the library
(`organization_coverage_problems` — empty, tested), and
`composition_for_specialist(library, org, id)` builds each specialist's
inherited skill set — its declared skills plus their transitive closure.
Neither the organization nor Prime changed to gain this; the library
consumes their public registries.

## The catalog (38 skills)

34 organization-required skills plus 4 coverage-mandated additions
(`git-workflow`, `configuration-management`, `redis-caching`,
`sqlalchemy-data-access` — Git/GitHub, Configuration Management, Redis, and
SQLAlchemy from the Phase 3A coverage list; TypeScript/HTML/CSS ride the
web skills' technology metadata). By domain: fastapi 4 · python 3 ·
production 10 · web 4 · flutter 4 · android 2 · ai-integration 6 ·
software-engineering 9 — the count decision (38 ≈ "approximately 35") trades
two-skill mergers away in favor of single-responsibility purity, and is
recorded here deliberately.

## Design rules

1. **One responsibility per skill**; overlap is resolved by scope
   boundaries stated in each skill's Scope section (e.g. query-optimization
   diagnoses, sqlalchemy-data-access structures, database-operations
   operates).
2. **Reference, never restate** — enforced by the Standards-section
   validator.
3. **Technology-specific or it isn't a skill** — generic advice belongs in
   the DNA; every skill declares its technologies and versions.
4. **Versioned independently**, semver per package; upgrade notes accrete;
   deprecation points at a successor.
5. **Composable by construction** — dependencies declared, conflicts
   declared, compatibility intersectable.

## Phase 3B hand-off

Specialist implementations receive their spec *and* their skill
composition: the ordered `instructions.md` bodies enter context as the
specialist's method (via the knowledge/context path, budget-bounded).
The plugin set remains the other Phase 3 build track; skills reference
plugins only as named capabilities.
