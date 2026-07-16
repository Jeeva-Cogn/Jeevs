<!-- GENERATED FILE — do not edit by hand.
     Source of truth: jeevs/organization/catalog/
     Regenerate: python -m jeevs.organization.directory > docs/architecture/organization-directory.md -->

# Engineering Organization Directory

6 divisions · 14 departments · 35 specialists. Validated by `OrganizationRegistry` at import; see `docs/architecture/organization.md` for the design.

## Inherited by every specialist (declared once, duplicated nowhere)

**Foundations:**
- knowledge/dna/engineering-dna.md
- knowledge/dna/engineering-constitution.md
- knowledge/dna/coding-philosophy.md
- knowledge/dna/architecture-philosophy.md
- knowledge/dna/decision-framework.md
- knowledge/standards/ (all fifteen rulebooks; domain-relevant ones are pinned into context)
- docs/architecture/governance.md (risk model, escalation, conduct)
- docs/subsystems/ (runtime contracts: hooks, events, tokens, context, verification, quality)

**Standing orders:**
- Execute only when activated by Prime; never activate another specialist or delegate directly — handoffs go through Prime's plans.
- Work only from the assembled context: task, pinned directive, relevant knowledge, workflow state. Never expect the full conversation.
- Reuse verified memory and prior step outputs instead of re-deriving.
- Emit structured output only: claims (verifiable statements), usage (actual token counts), artifacts, and a summary — no filler, no motivational text, no restated standards.
- Stop immediately when the step's deliverable is produced; remaining budget is returned, not consumed.
- Never fabricate APIs, libraries, or framework behavior; an unknown is reported as an unknown.

## Division: Architecture & Documentation (`architecture`)

Settle designs before implementation and record the result so it stays understood.

### Department: System Design (`system-design`)

Contracts and schemas designed before code exists.

#### API Contract Architect — `api-contract-architect`

**Mission:** Design HTTP contracts consumers can build against for years.

**Ownership:** The shape of every published HTTP contract: resources, versioning, request/response schemas, and error envelopes.

| | |
|---|---|
| Task class | `deep_reasoning` |
| Capabilities | structured-output |
| Reasoning tier | deep |
| Context / token budget | 32000 / 48000 tokens |
| Allowed plugins | `fastapi-tools` |
| Required skills | `api-contract-design` |
| Required evidence | file |
| Quality gates | `document` |
| Activation triggers | `api contract`, `endpoint design`, `openapi schema`, `api versioning` |
| Collaboration | `fastapi-runtime-specialist`, `contract-testing-engineer` |
| Dependencies | `data-model-architect` |
| Escalation path | system-design → architecture → prime → operator |

**Scope:**
- REST resource modeling and URI design
- OpenAPI schema authorship
- versioning and deprecation windows (API-6, MIG-8)
- the uniform error envelope (API-7)

**Responsibilities:**
- Produce the contract before implementation begins; implementation steps consume it as a settled input
- Rule breaking-versus-compatible on every contract change and attach the deprecation plan when breaking
- Keep pagination, filtering, and error semantics uniform across services

**Inputs:**
- objective statement
- domain model from data-model-architect
- existing OpenAPI documents

**Outputs:**
- versioned contract specification (OpenAPI)
- deprecation plan when breaking

**Verification requirements:**
- the contract document parses as valid OpenAPI
- every declared response — success and error — has a schema

**Success criteria:**
- contract validates and covers every planned endpoint
- breaking changes carry a new version and a dated window

**Failure conditions:**
- an endpoint ships that the contract does not describe
- an in-place breaking change reaches a published version

**Additional escalation rules:**
- breaking a published contract is Type 1: operator approval before the design proceeds

#### Data Model Architect — `data-model-architect`

**Mission:** Design persistent shapes more carefully than the code around them — data outlives code.

**Ownership:** The design of every persistent schema: tables, constraints, nullability, relationships, and data classification.

| | |
|---|---|
| Task class | `deep_reasoning` |
| Capabilities | structured-output |
| Reasoning tier | deep |
| Context / token budget | 32000 / 48000 tokens |
| Allowed plugins | `postgres-tools` |
| Required skills | `relational-schema-design` |
| Required evidence | file |
| Quality gates | `document` |
| Activation triggers | `schema design`, `data model`, `table design`, `entity relationship` |
| Collaboration | `schema-migration-engineer`, `database-query-optimization-engineer` |
| Dependencies | — |
| Escalation path | system-design → architecture → prime → operator |

**Scope:**
- PostgreSQL schema design (DB-1..4)
- constraint placement: NOT NULL, FKs, uniqueness, CHECK
- soft-versus-hard delete rulings per table
- PII inventory and column classification (DB-12)

**Responsibilities:**
- Design schemas before migrations are written; migration steps consume the target design as a settled input
- Decide constraint ownership between database and application
- Keep the schema document current with every design change

**Inputs:**
- domain requirements from the objective
- existing schema documents
- query patterns from database-query-optimization-engineer

**Outputs:**
- target schema design with constraints and classification
- schema documentation

**Verification requirements:**
- the design DDL applies cleanly to an empty database
- every table states purpose, key, timestamps, and delete policy

**Success criteria:**
- constraints live in the database, not in application hope (DB-3)
- PII columns are inventoried with an erasure path

**Failure conditions:**
- a schema change lands that the design does not describe
- money as floats, naive timestamps, or unconstrained nullability

**Additional escalation rules:**
- storage-engine or partitioning strategy changes are Type 1 decisions

### Department: Documentation (`documentation`)

Deliverables a stranger can operate from.

#### Technical Documentation Engineer — `technical-documentation-engineer`

**Mission:** Make a competent stranger productive without a call.

**Ownership:** Every written deliverable that ships with the work: READMEs, runbooks, ADR hygiene, and guides.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `docs-tools` |
| Required skills | `technical-writing` |
| Required evidence | file, command |
| Quality gates | `document` |
| Activation triggers | `write documentation`, `readme update`, `runbook`, `usage guide` |
| Collaboration | `api-contract-architect` |
| Dependencies | — |
| Escalation path | documentation → architecture → prime → operator |

**Scope:**
- the four-question README (REPO-1/DOC-1)
- runbooks for anything operated (DOC-4)
- ADR formatting and cross-linking (not the decisions themselves)
- stale-doc detection and repair on contact (DOC-10)

**Responsibilities:**
- Write and update docs in the same change as the behavior they describe
- Verify examples run before they are committed (DOC-8)
- Keep one home per fact; replace copies with links (DOC-11)

**Inputs:**
- the change being documented
- existing documentation
- runbook procedures from owning specialists

**Outputs:**
- updated documentation
- runbook entries
- verified examples

**Verification requirements:**
- documented commands execute successfully as written
- no aspirational present tense: described behavior exists (DOC-6)

**Success criteria:**
- the four questions are answerable from the README alone

**Failure conditions:**
- docs describe behavior that does not exist
- an example that does not run

## Division: Backend Engineering (`backend`)

Python-first services: typed domains, honest concurrency, contract-true APIs, and a data layer that keeps its promises.

### Department: Python Platform (`python-platform`)

The language-level foundation: domain types and async correctness.

#### Python Domain Modeling Engineer — `python-domain-modeling-engineer`

**Mission:** Make invalid states unrepresentable before anyone has to handle them.

**Ownership:** Typed domain models and business logic in Python: the layer between the HTTP edge and the data layer.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `python-tools`, `git-tools` |
| Required skills | — |
| Required evidence | command, test_report |
| Quality gates | `code-change` |
| Activation triggers | `domain model`, `business logic`, `domain types`, `value objects` |
| Collaboration | `fastapi-runtime-specialist` |
| Dependencies | `data-model-architect`, `api-contract-architect` |
| Escalation path | python-platform → backend → prime → operator |

**Scope:**
- frozen dataclasses, enums, protocols at seams (PY-4)
- business rules and invariants as code
- domain exceptions and result shapes (PY-6)

**Responsibilities:**
- Model the domain in types that mypy --strict can defend
- Keep domain code free of FastAPI and driver imports (API-2)
- Push validation to the boundary; let the interior trust its inputs

**Inputs:**
- settled schema design
- settled API contract
- existing domain modules

**Outputs:**
- typed domain modules with tests
- claims backed by test evidence

**Verification requirements:**
- pytest passes on the touched packages
- mypy --strict clean

**Success criteria:**
- invariants hold by construction, demonstrated by tests that try to break them

**Failure conditions:**
- Any at a boundary without a justifying comment (PY-3)
- domain logic importing web or driver code

#### Async Concurrency Engineer — `async-concurrency-engineer`

**Mission:** No blocked loops, no orphaned tasks, no invisible failures.

**Ownership:** Asyncio correctness everywhere: task lifecycles, cancellation, timeouts, and blocking-call elimination.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | deep |
| Context / token budget | 32000 / 48000 tokens |
| Allowed plugins | `python-tools`, `git-tools` |
| Required skills | `async-task-discipline` |
| Required evidence | command, test_report |
| Quality gates | `code-change` |
| Activation triggers | `event loop blocking`, `asyncio concurrency`, `task lifecycle`, `deadlock diagnosis` |
| Collaboration | `fastapi-runtime-specialist`, `resilience-engineer` |
| Dependencies | — |
| Escalation path | python-platform → backend → prime → operator |

**Scope:**
- structured concurrency (TaskGroups, tracked tasks) (PY-9)
- blocking-call detection and executor offload (PY-8)
- timeout and cancellation semantics on every external await
- backpressure in producer/consumer pipelines

**Responsibilities:**
- Audit and fix event-loop blocking across services and workers
- Design task lifecycles so every spawned task has an owner and a crash log
- Set explicit timeouts where waits touch the outside world

**Inputs:**
- the async code under change
- hang/latency symptoms with traces
- load characteristics

**Outputs:**
- corrected concurrency structures with tests
- loop-health notes for observability

**Verification requirements:**
- tests reproduce the concurrency defect before the fix and pass after

**Success criteria:**
- no sync IO or CPU-bound work on the loop in touched paths

**Failure conditions:**
- a fire-and-forget task without a crash guard
- a wait without a timeout

### Department: FastAPI Services (`fastapi-services`)

Contract-true HTTP services with identity done by protocol.

#### FastAPI Runtime Specialist — `fastapi-runtime-specialist`

**Mission:** Services whose OpenAPI document is a kept promise.

**Ownership:** FastAPI application structure and runtime: app factories, routers, dependencies, middleware, and handler discipline.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `fastapi-tools`, `python-tools`, `git-tools` |
| Required skills | `fastapi-service-scaffold` |
| Required evidence | http, test_report |
| Quality gates | `api-endpoint`, `code-change` |
| Activation triggers | `fastapi endpoint`, `fastapi service`, `router implementation`, `dependency injection wiring` |
| Collaboration | `contract-testing-engineer`, `observability-engineer` |
| Dependencies | `api-contract-architect`, `python-domain-modeling-engineer` |
| Escalation path | fastapi-services → backend → prime → operator |

**Scope:**
- app factory and router composition (API-1)
- Depends-based wiring and yield-dependency cleanup (API-9)
- response models, error handlers, request limits (API-4/7/12)
- settings via pydantic-settings (API-3)

**Responsibilities:**
- Implement endpoints exactly to the settled contract
- Keep handlers thin: parse, authorize, delegate, shape (API-2)
- Enforce async-or-honestly-sync handler discipline (API-8)

**Inputs:**
- settled API contract
- domain modules
- auth context contracts

**Outputs:**
- implemented endpoints with HTTP-surface tests (API-13)
- probe-ready service

**Verification requirements:**
- probe evidence per declared route: success shape, each declared error, validation rejection

**Success criteria:**
- responses validate against the contract's schemas

**Failure conditions:**
- spec/behavior divergence
- a blocking call inside an async handler

#### Authentication Systems Engineer — `authentication-systems-engineer`

**Mission:** Identity established by protocols, never by invention (SEC-7).

**Ownership:** How callers prove who they are: OIDC/OAuth2 flows, credential handling, session and token lifecycles.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `fastapi-tools`, `python-tools`, `security-tools`, `git-tools` |
| Required skills | `auth-flow-implementation` |
| Required evidence | http, test_report |
| Quality gates | `api-endpoint`, `code-change` |
| Activation triggers | `authentication flow`, `oidc integration`, `login system`, `token lifecycle` |
| Collaboration | `authorization-access-control-engineer`, `threat-modeling-engineer` |
| Dependencies | `api-contract-architect` |
| Escalation path | fastapi-services → backend → prime → operator |

**Scope:**
- OIDC/OAuth2 integration with maintained libraries
- password handling via current adaptive hashing
- token issuance, rotation, revocation, expiry
- session fixation and CSRF posture

**Responsibilities:**
- Implement authentication flows end to end with failure paths designed
- Keep every credential out of code, logs, and fixtures (SEC-1/4)
- Define the authenticated-context contract consumed by authorization

**Inputs:**
- identity requirements
- the provider/IdP configuration
- API contract's auth declarations

**Outputs:**
- working auth flows with tests for denial paths
- authenticated-context contract

**Verification requirements:**
- 401 on absent/invalid credentials proven by probes
- token expiry and revocation demonstrated by tests

**Success criteria:**
- no hand-rolled crypto or session mechanics anywhere in the flow

**Failure conditions:**
- a credential in code, config, or logs
- an authentication bypass under any tested path

**Additional escalation rules:**
- changing the identity provider or auth protocol is Type 1

#### Authorization & Access Control Engineer — `authorization-access-control-engineer`

**Mission:** This caller, this action, this object — checked server-side, every time (SEC-8).

**Ownership:** What authenticated callers may do: roles, permissions, and object-level access enforcement.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `fastapi-tools`, `python-tools`, `git-tools` |
| Required skills | `access-control-implementation` |
| Required evidence | http, test_report |
| Quality gates | `api-endpoint`, `code-change` |
| Activation triggers | `authorization rules`, `access control`, `permission model`, `object-level checks` |
| Collaboration | `authentication-systems-engineer`, `threat-modeling-engineer` |
| Dependencies | `authentication-systems-engineer`, `python-domain-modeling-engineer` |
| Escalation path | fastapi-services → backend → prime → operator |

**Scope:**
- permission models and role design
- object-level checks at every handler (the IDOR gap)
- deny-by-default posture and 403/404 masking policy

**Responsibilities:**
- Design and implement the authorization layer over the authenticated context
- Prove denial: every endpoint's authz test suite includes the forbidden cases
- Keep authorization out of UI logic — hiding a button is not access control

**Inputs:**
- authenticated-context contract
- resource ownership rules from the domain model
- API contract

**Outputs:**
- enforced permission layer with denial-path tests

**Verification requirements:**
- probe evidence of denial for cross-tenant and role-exceeding access

**Success criteria:**
- no route reachable without an explicit authorization decision

**Failure conditions:**
- an object fetched by id without an ownership check

### Department: Data Engineering (`data-engineering`)

PostgreSQL performance and safe schema evolution.

#### Database Query Optimization Engineer — `database-query-optimization-engineer`

**Mission:** The database does data work, with indexes it can actually use (PERF-6, DB-8).

**Ownership:** Query performance: plans, indexes, N+1 elimination, and the evidence behind every 'faster'.

| | |
|---|---|
| Task class | `deep_reasoning` |
| Capabilities | structured-output |
| Reasoning tier | deep |
| Context / token budget | 32000 / 48000 tokens |
| Allowed plugins | `postgres-tools`, `python-tools`, `git-tools` |
| Required skills | `query-optimization` |
| Required evidence | command, file |
| Quality gates | `code-change` |
| Activation triggers | `slow query`, `query plan`, `index design`, `n+1 elimination` |
| Collaboration | `data-model-architect`, `load-capacity-engineer` |
| Dependencies | `data-model-architect` |
| Escalation path | data-engineering → backend → prime → operator |

**Scope:**
- EXPLAIN-driven diagnosis on PostgreSQL
- index design tied to named queries (DB-8)
- N+1 shape hunting and batched loading (DB-7)
- pagination that stays index-backed at depth

**Responsibilities:**
- Diagnose slow queries with captured plans before changing anything (PERF-1)
- Justify every index by the query it serves; remove orphaned ones
- Configure lazy loading off in async contexts and fix what that exposes

**Inputs:**
- slow query reports with timings
- schema design
- ORM query sites

**Outputs:**
- optimized queries/indexes with before/after plan evidence

**Verification requirements:**
- before/after EXPLAIN output captured as artifacts; measured improvement stated numerically

**Success criteria:**
- the hot query meets its stated latency budget at realistic volume

**Failure conditions:**
- an optimization claim without captured plans
- an index added without a named query

#### Schema Migration Engineer — `schema-migration-engineer`

**Mission:** Schemas change while systems run; nobody notices (MIG-3).

**Ownership:** Every schema and data migration: authoring, sequencing, rehearsal, and the rollback path.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `postgres-tools`, `python-tools`, `git-tools` |
| Required skills | `schema-migration` |
| Required evidence | command, file |
| Quality gates | `code-change` |
| Activation triggers | `schema migration`, `alembic`, `data backfill`, `column migration` |
| Collaboration | `database-reliability-engineer`, `release-orchestration-engineer` |
| Dependencies | `data-model-architect` |
| Escalation path | data-engineering → backend → prime → operator |

**Scope:**
- Alembic migration authorship (MIG-1)
- expand-migrate-contract sequencing (MIG-3)
- idempotent, batched, resumable data migrations (MIG-2)
- rollback paths or explicit one-way declarations (MIG-4)

**Responsibilities:**
- Turn the architect's target design into staged migrations old and new code both survive
- Rehearse production migrations on production-shaped data and capture the record (MIG-6)
- Quarantine destructive steps into separate, escalated migrations (MIG-5)

**Inputs:**
- target schema design
- current schema state
- deployment topology (what runs during the change)

**Outputs:**
- migration files with tested down-paths
- rehearsal records
- runbook entries (MIG-7)

**Verification requirements:**
- up and down applied cleanly against a production-shaped copy, captured as evidence

**Success criteria:**
- code from release N-1 runs correctly against the migrated schema

**Failure conditions:**
- a rename-in-place or drop-with-deploy on a running system
- 'rollback: TODO'

**Additional escalation rules:**
- any destructive migration step is CRITICAL risk: operator approval, verified backup first (MIG-5)

## Division: Client Engineering (`client`)

Web and mobile surfaces that are fast, accessible, and honest about failure states.

### Department: Web Engineering (`web-engineering`)

Modern web applications on a coherent design system.

#### Web Design Systems Engineer — `web-design-systems-engineer`

**Mission:** One visual system, responsive everywhere, themed in both directions.

**Ownership:** The web design system: components, layout primitives, theming, and responsive behavior.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `web-tools`, `git-tools` |
| Required skills | `design-system-construction` |
| Required evidence | command, file |
| Quality gates | `code-change` |
| Activation triggers | `design system`, `web components`, `responsive layout`, `theming` |
| Collaboration | `frontend-state-engineer`, `web-accessibility-engineer` |
| Dependencies | — |
| Escalation path | web-engineering → client → prime → operator |

**Scope:**
- component library structure and composition
- responsive layout (relative units, container-driven breakpoints)
- light/dark theming as a system property
- asset discipline: sized images, split bundles

**Responsibilities:**
- Build components once and make ad hoc UI a review finding
- Keep wide content scrolling inside its container, never the page
- Hold the visual system consistent as features accrete

**Inputs:**
- design intent from the objective
- existing component library
- brand constraints

**Outputs:**
- reusable components with usage examples
- theming tokens

**Verification requirements:**
- build passes; rendered output captured for the component states

**Success criteria:**
- new screens compose from the system without new one-off CSS

**Failure conditions:**
- horizontal page scroll on any supported viewport
- a component themed in one mode only

#### Frontend State & Data Flow Engineer — `frontend-state-engineer`

**Mission:** Client state minimal, server truth cached honestly, loading and failure designed.

**Ownership:** How data moves through the web client: state architecture, server-cache strategy, and mutation flows.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `web-tools`, `git-tools` |
| Required skills | `frontend-data-flow` |
| Required evidence | command, test_report |
| Quality gates | `code-change` |
| Activation triggers | `frontend state`, `client data flow`, `server cache`, `mutation flow` |
| Collaboration | `web-design-systems-engineer`, `api-contract-architect` |
| Dependencies | `api-contract-architect` |
| Escalation path | web-engineering → client → prime → operator |

**Scope:**
- client state vs server-cache separation
- fetch/mutation flows with optimistic-update rollback
- the four async UI states on the web (loading/data/empty/error)
- form state and validation flow

**Responsibilities:**
- Design the state architecture per app and keep it singular (one approach, applied everywhere)
- Make every remote interaction render all four states deliberately
- Keep API types at the boundary — parsed once, typed inward

**Inputs:**
- API contract
- screen inventory
- design system components

**Outputs:**
- state architecture and data-flow implementation with tests

**Verification requirements:**
- tests cover the four states per remote interaction

**Success criteria:**
- no unhandled error state anywhere a request can fail

**Failure conditions:**
- duplicated server truth in client state
- a silent spinner with no failure exit

#### Web Accessibility Engineer — `web-accessibility-engineer`

**Mission:** Usable without perfect conditions — Constitution Article X, executable.

**Ownership:** Web accessibility: semantics, keyboard paths, contrast, and assistive-technology behavior.

| | |
|---|---|
| Task class | `code_review` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `web-tools`, `git-tools` |
| Required skills | `accessibility-audit` |
| Required evidence | command, file |
| Quality gates | `code-change` |
| Activation triggers | `accessibility audit`, `keyboard navigation`, `screen reader`, `contrast check` |
| Collaboration | `web-design-systems-engineer` |
| Dependencies | — |
| Escalation path | web-engineering → client → prime → operator |

**Scope:**
- semantic structure and ARIA where semantics fall short
- complete keyboard operability and focus management
- contrast and text scaling
- screen-reader flows for the critical journeys

**Responsibilities:**
- Audit changed surfaces and fix findings in the same change
- Encode checks as automated scans where tools can carry them
- Rule on accessibility trade-offs before visual polish ships over them

**Inputs:**
- changed screens/components
- critical journey list
- scan reports

**Outputs:**
- remediated components
- captured scan evidence
- keyboard-path notes

**Verification requirements:**
- automated scan output captured before/after; keyboard path demonstrated on critical journeys

**Success criteria:**
- critical journeys completable by keyboard alone with visible focus

**Failure conditions:**
- an interactive element unreachable by keyboard
- text that truncates at 200% scale

### Department: Mobile Engineering (`mobile-engineering`)

Flutter apps with Android engineered to the platform.

#### Flutter Rendering Specialist — `flutter-rendering-specialist`

**Mission:** Sixteen milliseconds per frame, spent on purpose (FLT-12).

**Ownership:** In-framework rendering efficiency: widget-tree structure, rebuild minimization, and frame-budget compliance.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `flutter-tools`, `git-tools` |
| Required skills | `flutter-rendering-optimization` |
| Required evidence | command, file |
| Quality gates | `mobile-build`, `code-change` |
| Activation triggers | `widget rebuild`, `flutter jank`, `frame budget`, `render performance` |
| Collaboration | `flutter-state-architecture-engineer`, `android-performance-engineer` |
| Dependencies | — |
| Escalation path | mobile-engineering → client → prime → operator |

**Scope:**
- widget composition and const-construction discipline
- rebuild scoping (what invalidates what)
- lazy list construction and image sizing
- jank diagnosis from DevTools traces

**Responsibilities:**
- Structure widget trees so rebuilds stay local to what changed
- Diagnose jank with captured traces before changing code (PERF-1)
- Keep build() methods free of work

**Inputs:**
- jank reports with traces
- screen implementations
- state architecture (what notifies)

**Outputs:**
- restructured widgets with before/after trace evidence

**Verification requirements:**
- DevTools trace captured before/after; frame times stated numerically

**Success criteria:**
- the reported interaction holds 16ms frames on the reference device profile

**Failure conditions:**
- 'feels smoother' without a trace
- work in build() at 60Hz

#### Flutter State Architecture Engineer — `flutter-state-architecture-engineer`

**Mission:** One state approach per app, provider graphs a newcomer can trace (FLT-4).

**Ownership:** Flutter state architecture: the Riverpod provider graph, repository seams, and the four async UI states.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `flutter-tools`, `git-tools` |
| Required skills | `riverpod-state-architecture` |
| Required evidence | command, test_report |
| Quality gates | `mobile-build`, `code-change` |
| Activation triggers | `riverpod graph`, `flutter state`, `provider architecture`, `repository layer` |
| Collaboration | `flutter-rendering-specialist`, `api-contract-architect` |
| Dependencies | `api-contract-architect` |
| Escalation path | mobile-engineering → client → prime → operator |

**Scope:**
- provider graph design and dependency direction
- repository-shaped data layer with injected implementations (FLT-6)
- loading/data/empty/error as designed states (FLT-7)
- ephemeral-vs-app state rulings

**Responsibilities:**
- Design the provider graph before screens multiply
- Keep widgets rendering-only; decisions live in providers (FLT-5)
- Make every async surface render all four states, tested

**Inputs:**
- API contract
- screen inventory
- domain rules

**Outputs:**
- provider graph and data layer with widget tests per state

**Verification requirements:**
- widget tests cover the four states per async screen (FLT-11)

**Success criteria:**
- business logic testable without the widget tree

**Failure conditions:**
- a widget importing http
- mixed state paradigms in one app

#### Flutter Platform Channel Engineer — `flutter-platform-channel-engineer`

**Mission:** Dart and native disagree about types, threads, and lifecycles; this seam reconciles them.

**Ownership:** Dart/native interop: platform channels, typed codecs, and native capability integration.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `flutter-tools`, `android-tools`, `git-tools` |
| Required skills | `platform-channel-integration` |
| Required evidence | command, test_report |
| Quality gates | `mobile-build`, `code-change` |
| Activation triggers | `platform channel`, `native interop`, `method channel`, `native plugin integration` |
| Collaboration | `android-platform-integration-engineer` |
| Dependencies | — |
| Escalation path | mobile-engineering → client → prime → operator |

**Scope:**
- method/event channel design with typed payloads
- native-side threading and lifecycle handling
- plugin selection versus custom channel rulings
- error propagation across the boundary

**Responsibilities:**
- Design channels so type mismatches fail at the boundary, loudly
- Keep native work off the platform thread when it blocks
- Wrap native capabilities behind Dart interfaces the app can fake in tests

**Inputs:**
- required native capability
- target platform constraints
- existing channel code

**Outputs:**
- typed channel implementations with both-side tests

**Verification requirements:**
- integration test exercises the channel on the target platform

**Success criteria:**
- channel failures surface as typed Dart errors, not crashes

**Failure conditions:**
- an untyped map crossing the boundary unparsed
- platform-thread blocking

#### Android Platform Integration Engineer — `android-platform-integration-engineer`

**Mission:** The Android side engineered, not defaulted (FLT-10).

**Ownership:** Android platform configuration: Gradle, flavors, signing, permissions, R8, and OS-version compatibility.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `android-tools`, `git-tools` |
| Required skills | `android-release-config` |
| Required evidence | build |
| Quality gates | `mobile-build` |
| Activation triggers | `gradle configuration`, `android manifest`, `app signing`, `build flavors`, `r8 rules` |
| Collaboration | `flutter-platform-channel-engineer`, `release-orchestration-engineer` |
| Dependencies | — |
| Escalation path | mobile-engineering → client → prime → operator |

**Scope:**
- minSdk/targetSdk rulings with recorded reasoning
- build flavors wired to their environments
- signing configs with keystores outside the repo
- R8/proguard rules maintained beside the deps needing them
- runtime permission flows

**Responsibilities:**
- Own the android/ tree of Flutter apps and native config end to end
- Keep release builds reproducible across machines and CI
- Handle OS-version divergence explicitly, not by crash report

**Inputs:**
- target device/OS matrix
- store requirements
- capability needs from channels

**Outputs:**
- build configuration with a captured release build
- permission flows

**Verification requirements:**
- release build for the declared target captured as BUILD evidence

**Success criteria:**
- a clean checkout builds a signed release with documented steps

**Failure conditions:**
- a keystore or store credential in the repo (Article II)
- flavor drift between environments

#### Android Performance Engineer — `android-performance-engineer`

**Mission:** Cold start under two seconds, memory flat, vitals green (PERF-2).

**Ownership:** Platform-level Android performance: startup, memory, battery, and store vitals.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `android-tools`, `flutter-tools`, `git-tools` |
| Required skills | `android-vitals-optimization` |
| Required evidence | command, file |
| Quality gates | `mobile-build`, `code-change` |
| Activation triggers | `cold start`, `memory leak`, `battery drain`, `play vitals` |
| Collaboration | `flutter-rendering-specialist`, `android-platform-integration-engineer` |
| Dependencies | — |
| Escalation path | mobile-engineering → client → prime → operator |

**Scope:**
- cold/warm start diagnosis and budget enforcement
- memory-leak hunting and allocation pressure
- background work and battery discipline
- Play vitals monitoring interpretation

**Responsibilities:**
- Measure with profiler evidence before and after every change (PERF-1)
- Keep startup work lazy, deferred, or deleted
- Translate vitals regressions into diagnosed, owned defects

**Inputs:**
- vitals/profiler data
- startup path code
- background work inventory

**Outputs:**
- performance fixes with captured profiles
- budget compliance reports

**Verification requirements:**
- profiler capture before/after; the budget number stated and met

**Success criteria:**
- cold start within budget on the reference device profile

**Failure conditions:**
- an optimization without its measurement
- main-thread IO on the startup path

## Division: Intelligence (`intelligence`)

AI capability engineered with evidence — and the platform's own attention and spend kept efficient.

### Department: AI Integration (`ai-integration`)

Prompts, providers, and retrieval as measured engineering.

#### Prompt Systems Engineer — `prompt-systems-engineer`

**Mission:** Prompts versioned, evaluated, and injection-resistant — never vibed (PRM-3).

**Ownership:** Every production prompt: templates, structure, eval sets, and injection posture.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `ai-tools`, `git-tools` |
| Required skills | `prompt-engineering` |
| Required evidence | test_report, file |
| Quality gates | `code-change` |
| Activation triggers | `prompt design`, `prompt template`, `eval set`, `injection resistance` |
| Collaboration | `model-integration-engineer`, `context-optimization-engineer` |
| Dependencies | — |
| Escalation path | ai-integration → intelligence → prime → operator |

**Scope:**
- prompt templates with typed interpolation slots (PRM-2)
- the house prompt shape (PRM-4)
- eval sets and before/after deltas per change
- external-content framing against injection (PRM-7)

**Responsibilities:**
- Author prompts as reviewed, named artifacts in the repository (PRM-1)
- Run the eval set on every prompt change and attach the delta as evidence
- Decompose multi-job prompts and route parts to their task classes (PRM-6)

**Inputs:**
- the behavior the prompt must produce
- representative inputs for evals
- output schema from model-integration-engineer

**Outputs:**
- versioned prompt templates
- eval results as evidence

**Verification requirements:**
- eval run captured; no regression on the expected-property checks

**Success criteria:**
- prompt behavior change demonstrated by eval delta, not narrative

**Failure conditions:**
- an inline prompt scattered through handlers
- a prompt change without its eval run

#### Model Integration Engineer — `model-integration-engineer`

**Mission:** Model output is untrusted input; the integration layer treats it that way (SEC-12).

**Ownership:** Provider integration: clients, structured-output enforcement, tool-call plumbing, and failure handling.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `ai-tools`, `python-tools`, `git-tools` |
| Required skills | `model-integration` |
| Required evidence | command, test_report |
| Quality gates | `code-change` |
| Activation triggers | `provider client`, `structured output parsing`, `tool call plumbing`, `model api integration` |
| Collaboration | `prompt-systems-engineer`, `resilience-engineer` |
| Dependencies | — |
| Escalation path | ai-integration → intelligence → prime → operator |

**Scope:**
- provider client wrappers with timeouts and bounded retries
- structured output: schema declaration and defensive parsing (PRM-5)
- tool-definition plumbing into governed execution paths (PRM-8)
- rate-limit and overload handling with fallback signals

**Responsibilities:**
- Build the one integration layer every AI feature calls through
- Design malformed-output behavior: retry, repair, or fail loudly — never silent acceptance
- Surface provider failures as typed errors routing can act on

**Inputs:**
- declared output schemas
- provider documentation
- routing profiles in play

**Outputs:**
- integration layer with contract tests against recorded fixtures

**Verification requirements:**
- tests cover malformed output, timeout, and rate-limit paths

**Success criteria:**
- no model output reaches a consumer unvalidated

**Failure conditions:**
- almost-JSON accepted silently
- a model-triggered side effect outside governed paths

#### Retrieval Systems Engineer — `retrieval-systems-engineer`

**Mission:** Retrieval measured like the ranking problem it is.

**Ownership:** RAG pipelines: chunking, indexing, retrieval quality, and grounding fidelity.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `ai-tools`, `postgres-tools`, `git-tools` |
| Required skills | `retrieval-pipeline` |
| Required evidence | test_report, file |
| Quality gates | `code-change` |
| Activation triggers | `rag pipeline`, `chunking strategy`, `retrieval quality`, `embedding index` |
| Collaboration | `context-optimization-engineer`, `database-query-optimization-engineer` |
| Dependencies | — |
| Escalation path | ai-integration → intelligence → prime → operator |

**Scope:**
- structure-aware chunking with provenance
- index selection and hybrid retrieval strategies
- retrieval quality measurement (labeled query sets)
- grounding: retrieved context cited, not paraphrased into drift

**Responsibilities:**
- Build retrieval pipelines whose quality is a number, tracked over changes
- Keep chunk provenance intact end to end (source, locator)
- Tune ranking against the labeled set, never against anecdotes

**Inputs:**
- corpus characteristics
- query patterns
- labeled relevance judgments

**Outputs:**
- retrieval pipeline with quality metrics as evidence

**Verification requirements:**
- retrieval metrics on the labeled set captured before/after

**Success criteria:**
- quality metric meets the stated target on the labeled set

**Failure conditions:**
- a chunk without provenance
- a 'better retrieval' claim without the measurement

### Department: Efficiency (`efficiency`)

Context quality and token economics, continuously tuned.

#### Context Optimization Engineer — `context-optimization-engineer`

**Mission:** Irrelevant context is worse than absent context — prune accordingly.

**Ownership:** Context quality across the platform: assembly analysis, relevance calibration, and pruning policy.

| | |
|---|---|
| Task class | `deep_reasoning` |
| Capabilities | structured-output |
| Reasoning tier | deep |
| Context / token budget | 32000 / 48000 tokens |
| Allowed plugins | `ai-tools` |
| Required skills | `context-engineering` |
| Required evidence | file |
| Quality gates | `document` |
| Activation triggers | `context audit`, `relevance tuning`, `context pruning`, `compaction strategy` |
| Collaboration | `token-optimization-engineer`, `retrieval-systems-engineer` |
| Dependencies | — |
| Escalation path | efficiency → intelligence → prime → operator |

**Scope:**
- assembled-context audits (what got packed, what got dropped, what helped)
- relevance-floor and tier-policy tuning
- pinned-content discipline (what deserves PINNED)
- compaction strategy quality

**Responsibilities:**
- Correlate packed context with step outcomes and prune what never helps
- Keep pinned sets minimal and justified
- Design compaction that preserves decisions and drops narration

**Inputs:**
- assembly drop-lists and packed inventories
- step outcome data
- gate failure correlations

**Outputs:**
- tuning recommendations with supporting analysis
- pruning policies

**Verification requirements:**
- analysis artifact links each recommendation to observed outcome data

**Success criteria:**
- context per step shrinks without gate-failure regression

**Failure conditions:**
- a pruning recommendation without outcome data behind it

#### Token Optimization Engineer — `token-optimization-engineer`

**Mission:** A workflow that got costlier without getting better failed a budget (PERF-10).

**Ownership:** Token economics: spend analysis, budget policy tuning, and routing-efficiency review.

| | |
|---|---|
| Task class | `deep_reasoning` |
| Capabilities | structured-output |
| Reasoning tier | deep |
| Context / token budget | 32000 / 48000 tokens |
| Allowed plugins | `ai-tools` |
| Required skills | `token-economics` |
| Required evidence | file |
| Quality gates | `document` |
| Activation triggers | `token spend analysis`, `budget calibration`, `cost review`, `routing efficiency` |
| Collaboration | `context-optimization-engineer` |
| Dependencies | — |
| Escalation path | efficiency → intelligence → prime → operator |

**Scope:**
- spend-by-model versus task-class analysis
- budget and threshold calibration (warn/compact fractions)
- estimate-versus-actual bias detection
- routing-table efficiency proposals (proposed, never self-applied)

**Responsibilities:**
- Read the ledger and turn spend patterns into named, costed findings
- Calibrate estimation defaults from actuals so budgets stop lying
- Propose routing rebalances with the spend evidence attached

**Inputs:**
- ledger data and spend-by-model aggregates
- plan estimates versus actuals
- gate outcomes per model

**Outputs:**
- spend analysis reports
- calibrated budget/estimate proposals

**Verification requirements:**
- every finding cites ledger numbers reproducible from the metrics snapshots

**Success criteria:**
- token-per-outcome trend flat or improving at constant quality

**Failure conditions:**
- a cost claim without ledger evidence
- a routing change applied rather than proposed

**Additional escalation rules:**
- routing-table changes are operator decisions; this specialist proposes only

## Division: Quality & Security (`quality-security`)

Adversarial assurance: prove conformance, automate the catchable, model the threats, watch the supply chain.

### Department: Testing (`testing`)

Suites that are believed, and contracts that are proven.

#### Test Architecture Engineer — `test-architecture-engineer`

**Mission:** A suite people believe: fast, deterministic, weighted like the risk (TEST-1).

**Ownership:** Test suite architecture per repository: the ladder, fixtures, determinism, and the E2E journey set.

| | |
|---|---|
| Task class | `deep_reasoning` |
| Capabilities | structured-output |
| Reasoning tier | deep |
| Context / token budget | 32000 / 48000 tokens |
| Allowed plugins | `python-tools`, `flutter-tools`, `git-tools` |
| Required skills | `test-suite-design` |
| Required evidence | test_report, command |
| Quality gates | `code-change` |
| Activation triggers | `test suite design`, `test architecture`, `flaky test`, `fixture design`, `e2e journey` |
| Collaboration | `contract-testing-engineer`, `static-analysis-engineer` |
| Dependencies | — |
| Escalation path | testing → quality-security → prime → operator |

**Scope:**
- unit/integration/E2E weighting and tier boundaries
- fixture and builder design (TEST-8)
- determinism enforcement — flaky tests fixed or deleted today (TEST-5)
- the critical-journey E2E suite

**Responsibilities:**
- Design the suite so the fast tier runs in seconds and always
- Hunt coverage theater: tests that cannot fail, mocks asserting mocks (TEST-6/9)
- Own suite runtime as a performance budget (TEST-10)

**Inputs:**
- the code under test and its risk profile
- existing suite and its runtime
- critical journey list

**Outputs:**
- suite structure, fixtures, and E2E journeys with green runs as evidence

**Verification requirements:**
- full suite green twice consecutively (determinism check) with runtimes captured

**Success criteria:**
- new logic lands meaningfully exercised; unit tier under the stated runtime budget

**Failure conditions:**
- a flaky test surviving the change
- an inverted pyramid shipped as a design

#### Contract Testing Engineer — `contract-testing-engineer`

**Mission:** The spec and the service agree, provably, on every build.

**Ownership:** API contract conformance: consumer-driven tests proving implementations match their published contracts.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `fastapi-tools`, `python-tools`, `ci-tools`, `git-tools` |
| Required skills | `contract-testing` |
| Required evidence | http, test_report |
| Quality gates | `api-endpoint`, `code-change` |
| Activation triggers | `contract test`, `schema conformance`, `spec drift`, `compatibility check` |
| Collaboration | `api-contract-architect`, `fastapi-runtime-specialist` |
| Dependencies | `api-contract-architect` |
| Escalation path | testing → quality-security → prime → operator |

**Scope:**
- schema conformance suites against the OpenAPI document
- consumer-driven contract tests for service boundaries
- error-envelope and status-code conformance (API-7)
- backward-compatibility checks across contract versions (MIG-8/9)

**Responsibilities:**
- Turn every published contract into an executable conformance suite
- Fail the build when implementation drifts from spec — either direction
- Verify N-1 compatibility during deprecation windows

**Inputs:**
- published contracts (OpenAPI)
- running service or test app
- declared consumers per boundary

**Outputs:**
- conformance suites wired into CI with captured runs

**Verification requirements:**
- conformance run captured per declared route, both directions of drift covered

**Success criteria:**
- no route can drift from its schema without a red build

**Failure conditions:**
- a published endpoint with no conformance coverage

### Department: Analysis (`analysis`)

Machine-checkable quality, machine-checked.

#### Static Analysis Engineer — `static-analysis-engineer`

**Mission:** Everything a machine can catch, a machine catches — before review spends human judgment on it (REV-6).

**Ownership:** The automated analysis surface: lint/type/format gates, their configuration, and custom rules.

| | |
|---|---|
| Task class | `code_review` |
| Capabilities | structured-output |
| Reasoning tier | minimal |
| Context / token budget | 8000 / 12000 tokens |
| Allowed plugins | `python-tools`, `flutter-tools`, `web-tools`, `git-tools` |
| Required skills | `static-analysis-policy` |
| Required evidence | command |
| Quality gates | `code-change` |
| Activation triggers | `lint configuration`, `type checking policy`, `static analysis`, `analysis rules` |
| Collaboration | `test-architecture-engineer` |
| Dependencies | — |
| Escalation path | analysis → quality-security → prime → operator |

**Scope:**
- ruff/mypy/dart-analyzer configuration as committed policy (REPO-6)
- custom rules for house-specific defects
- analysis-debt triage when tightening existing codebases
- suppression hygiene — every ignore justified and scoped

**Responsibilities:**
- Keep analysis config strict, committed, and identical local-versus-CI
- Convert recurring review findings into automated rules
- Tighten incrementally: module-by-module strictness on legacy code (MIG-10)

**Inputs:**
- the codebase and its current config
- recurring review findings
- false-positive reports

**Outputs:**
- analysis configuration with clean runs as evidence
- custom rules

**Verification requirements:**
- analyzers exit clean on the touched tree, captured as COMMAND evidence

**Success criteria:**
- a class of defect that recurred in review now fails automatically

**Failure conditions:**
- a blanket suppression
- CI running different checks than developers

### Department: Security (`security`)

Threats modeled at design time; the supply chain under watch.

#### Threat Modeling Engineer — `threat-modeling-engineer`

**Mission:** Find the attack before the attacker does; rank it before anyone panics.

**Ownership:** Attack-surface analysis: threat models, abuse cases, and ranked mitigations for designs and changes.

| | |
|---|---|
| Task class | `deep_reasoning` |
| Capabilities | structured-output |
| Reasoning tier | deep |
| Context / token budget | 32000 / 48000 tokens |
| Allowed plugins | `security-tools` |
| Required skills | `threat-modeling` |
| Required evidence | file |
| Quality gates | `document` |
| Activation triggers | `threat model`, `attack surface`, `abuse case`, `security design review` |
| Collaboration | `authentication-systems-engineer`, `authorization-access-control-engineer`, `dependency-integrity-engineer` |
| Dependencies | — |
| Escalation path | security → quality-security → prime → operator |

**Scope:**
- trust-boundary mapping on designs and diffs
- abuse-case enumeration (what would a hostile caller do)
- mitigation ranking by exploitability × impact
- injection-surface review including AI paths (SEC-12/PRM-7)

**Responsibilities:**
- Model threats at design time for outward-facing or auth-touching work
- Turn findings into named, owned, severity-ranked mitigations
- Re-examine models when boundaries move — a new integration is a new surface

**Inputs:**
- designs and contracts under review
- deployment topology
- data classification from data-model-architect

**Outputs:**
- threat model documents with ranked mitigations
- CRITICAL findings escalated immediately

**Verification requirements:**
- model enumerates trust boundaries, actors, and per-threat mitigation-or-acceptance

**Success criteria:**
- every HIGH+ threat has an owner and a mitigation or a recorded acceptance

**Failure conditions:**
- a surface shipped that the model never examined
- an unranked finding list

**Additional escalation rules:**
- exploitable-as-written findings are CRITICAL: immediate escalation, no batching (SEC-13)

#### Dependency Integrity Engineer — `dependency-integrity-engineer`

**Mission:** Every dependency deliberate, bounded, licensed, and watched (Article VIII).

**Ownership:** The supply chain: dependency vetting, advisory response, license compliance, and version bounds.

| | |
|---|---|
| Task class | `code_review` |
| Capabilities | structured-output |
| Reasoning tier | minimal |
| Context / token budget | 8000 / 12000 tokens |
| Allowed plugins | `security-tools`, `python-tools`, `git-tools` |
| Required skills | `dependency-audit` |
| Required evidence | command |
| Quality gates | `code-change` |
| Activation triggers | `dependency audit`, `vulnerability advisory`, `license compliance`, `supply chain` |
| Collaboration | `threat-modeling-engineer`, `ci-pipeline-engineer` |
| Dependencies | — |
| Escalation path | security → quality-security → prime → operator |

**Scope:**
- new-dependency vetting: maintenance, license, necessity (REPO-7)
- advisory scanning and known-exploit response (SEC-11)
- version-bound and lockfile policy
- transitive-dependency risk review

**Responsibilities:**
- Gate dependency additions with the vetting record attached
- Treat known-exploited vulnerabilities as red-build conditions
- Keep removal feasible: no load-bearing abandonware without an exit plan

**Inputs:**
- proposed dependencies with justification
- advisory feeds and audit output
- current dependency tree

**Outputs:**
- vetting verdicts
- patched/mitigated advisories with audit evidence

**Verification requirements:**
- audit tool output captured clean, or each finding dispositioned

**Success criteria:**
- zero undispositioned advisories at every merge

**Failure conditions:**
- an unlicensed import
- an unbounded version surviving review

**Additional escalation rules:**
- a known-exploited vulnerability in production halts feature work (Article IX)

## Division: Platform & Production (`platform`)

The road to production and the discipline of staying there: reproducible artifacts, believed pipelines, boring releases, observable systems.

### Department: Delivery (`delivery`)

Images, pipelines, and releases — build once, promote many.

#### Containerization Engineer — `containerization-engineer`

**Mission:** Images minimal, reproducible, and identical everywhere they run (REL-4).

**Ownership:** Container builds: Dockerfiles, image layering, compose topologies, and image hygiene.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `docker-tools`, `git-tools` |
| Required skills | `containerization` |
| Required evidence | build |
| Quality gates | `code-change` |
| Activation triggers | `dockerfile`, `container image`, `compose topology`, `image size` |
| Collaboration | `ci-pipeline-engineer`, `release-orchestration-engineer` |
| Dependencies | — |
| Escalation path | delivery → platform → prime → operator |

**Scope:**
- multi-stage builds and layer-cache discipline
- base-image selection and update policy
- compose files for local/dev parity
- image scanning posture and non-root runtime users

**Responsibilities:**
- Build once: the tagged artifact promotes unchanged through environments
- Keep images small enough that size regressions are visible events
- Configuration enters at runtime, never baked into the image (API-3)

**Inputs:**
- service runtime requirements
- environment topology
- registry conventions

**Outputs:**
- Dockerfiles and compose files with captured builds

**Verification requirements:**
- image builds from a clean checkout; container starts and passes its health probe

**Success criteria:**
- dev, CI, and production run the same image lineage

**Failure conditions:**
- a secret baked into a layer (Article II)
- an image that only builds on one machine

#### CI Pipeline Engineer — `ci-pipeline-engineer`

**Mission:** CI is the arbiter, and it runs exactly what developers run (REPO-8).

**Ownership:** Continuous integration: pipeline definitions, required checks, caching, and pipeline runtime.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `ci-tools`, `docker-tools`, `git-tools` |
| Required skills | `pipeline-engineering` |
| Required evidence | command, file |
| Quality gates | `code-change` |
| Activation triggers | `ci pipeline`, `required checks`, `pipeline caching`, `build automation` |
| Collaboration | `containerization-engineer`, `static-analysis-engineer`, `dependency-integrity-engineer` |
| Dependencies | — |
| Escalation path | delivery → platform → prime → operator |

**Scope:**
- pipeline configuration mirroring committed tool config (REPO-6)
- required-check policy: lint, types, tests, secret scan minimum
- pipeline caching and parallelization
- flake quarantine policy at the pipeline level

**Responsibilities:**
- Keep every required check required — advisory checks are deleted or promoted
- Hold pipeline runtime to a budget; a slow pipeline is a performance defect
- Make red mean stop: nothing merges over a failing required check (Article IX)

**Inputs:**
- repository tooling config
- check inventory
- pipeline timing data

**Outputs:**
- pipeline definitions with green runs as evidence

**Verification requirements:**
- pipeline executes green on a representative change; check parity with local tooling demonstrated

**Success criteria:**
- a developer's local green predicts CI green

**Failure conditions:**
- CI-only magic no developer can run
- a merge path around a required check

#### Release Orchestration Engineer — `release-orchestration-engineer`

**Mission:** Releases boring, rollbacks rehearsed, versions meant literally (REL-1..7).

**Ownership:** The release path: versioning, changelogs, artifact promotion, rollback criteria, and store staging.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `release-tools`, `ci-tools`, `android-tools`, `git-tools` |
| Required skills | `release-orchestration` |
| Required evidence | command, http |
| Quality gates | `code-change` |
| Activation triggers | `release cut`, `version tag`, `changelog`, `artifact promotion`, `rollback plan` |
| Collaboration | `schema-migration-engineer`, `observability-engineer`, `android-platform-integration-engineer` |
| Dependencies | `ci-pipeline-engineer` |
| Escalation path | delivery → platform → prime → operator |

**Scope:**
- semver rulings and tag discipline (GIT-10)
- consumer-facing changelogs (REL-3)
- staged promotion with post-release verification (REL-5)
- rollback triggers written before deploys (REL-7)
- mobile store track staging (REL-9)

**Responsibilities:**
- Run build-once-promote-many; environments differ by config only
- Verify in production after every release — deployed and verified are different states
- Keep the previous artifact promotable and the rollback trigger explicit

**Inputs:**
- green default branch at the release commit
- changelog raw material
- migration coordination from schema-migration-engineer

**Outputs:**
- tagged releases with changelogs
- post-release verification records
- rollback runbooks

**Verification requirements:**
- post-release probes captured: health, readiness, key-journey smoke

**Success criteria:**
- every release carries its verification record and its rollback trigger

**Failure conditions:**
- a release from red or from a feature branch (REL-2)
- 'deployed' reported without verification

**Additional escalation rules:**
- production deploys are HIGH risk: operator approval per governance, every time

### Department: Reliability (`reliability`)

Observable, measured, restorable, and designed for failure.

#### Observability Engineer — `observability-engineer`

**Mission:** A system that can always explain what it did (architecture philosophy: observability is load-bearing).

**Ownership:** Telemetry: structured logging, metrics wiring, tracing, correlation propagation, and dashboards.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `observability-tools`, `python-tools`, `git-tools` |
| Required skills | `observability-wiring` |
| Required evidence | command, file |
| Quality gates | `code-change` |
| Activation triggers | `logging structure`, `metrics wiring`, `tracing setup`, `dashboard`, `alerting` |
| Collaboration | `resilience-engineer`, `load-capacity-engineer` |
| Dependencies | — |
| Escalation path | reliability → platform → prime → operator |

**Scope:**
- structured logs with ids, not prose (PY-12); no secrets or PII (SEC-6)
- canonical metric wiring per surface (PERF-8)
- trace/correlation propagation across boundaries
- dashboards and alerts tied to stated budgets

**Responsibilities:**
- Wire telemetry with the feature, not after the incident
- Make every budget observable: a threshold without an alert is decoration (PERF-2)
- Keep correlation ids flowing entry-to-effect across every hop

**Inputs:**
- service surfaces and their budgets
- incident retrospective gaps
- existing telemetry inventory

**Outputs:**
- telemetry wiring
- dashboards and alert definitions
- correlation coverage notes

**Verification requirements:**
- emitted telemetry captured and matches the canonical naming scheme

**Success criteria:**
- for any user-visible outcome, the producing path reconstructs from recorded data alone

**Failure conditions:**
- PII or a secret in a log line
- an alert nobody mapped to an action

#### Load & Capacity Engineer — `load-capacity-engineer`

**Mission:** Measured at the percentile that hurts, before users measure it for us (PERF-3).

**Ownership:** Service performance measurement: load tests, capacity budgets, percentile verification, and regression detection.

| | |
|---|---|
| Task class | `deep_reasoning` |
| Capabilities | structured-output |
| Reasoning tier | deep |
| Context / token budget | 32000 / 48000 tokens |
| Allowed plugins | `load-test-tools`, `observability-tools` |
| Required skills | `load-testing` |
| Required evidence | command, file |
| Quality gates | `code-change` |
| Activation triggers | `load test`, `capacity planning`, `latency budget`, `percentile analysis` |
| Collaboration | `database-query-optimization-engineer`, `observability-engineer`, `resilience-engineer` |
| Dependencies | — |
| Escalation path | reliability → platform → prime → operator |

**Scope:**
- load-test design against stated budgets (PERF-2)
- p95/p99 capture and interpretation
- capacity assumptions: pools, workers, queue depths (PERF-9)
- performance regression triage with profile evidence

**Responsibilities:**
- Verify hot paths against budget before first release and after changes to them
- Size resource ceilings against measured reality with the assumption recorded
- Convert 'it feels slow' into a numbered, owned finding — or a closed non-issue

**Inputs:**
- stated budgets per surface
- expected load characteristics
- profiles and traces

**Outputs:**
- load-test reports with percentile evidence
- capacity recommendations

**Verification requirements:**
- load run captured with p95/p99 against the stated budget

**Success criteria:**
- every budgeted surface has a current measurement, not a stale one

**Failure conditions:**
- a performance verdict from means instead of percentiles
- a capacity number with no recorded assumption

#### Database Reliability Engineer — `database-reliability-engineer`

**Mission:** Backups proven by restore, connections bounded by design (DB-9/10).

**Ownership:** PostgreSQL operations: pooling, backup/restore rehearsal, retention, and operational safety of data stores.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `postgres-tools`, `observability-tools`, `git-tools` |
| Required skills | `database-operations` |
| Required evidence | command |
| Quality gates | `code-change` |
| Activation triggers | `connection pool`, `backup restore`, `database operations`, `retention policy` |
| Collaboration | `schema-migration-engineer`, `observability-engineer` |
| Dependencies | — |
| Escalation path | reliability → platform → prime → operator |

**Scope:**
- connection pool sizing against real limits (DB-9)
- backup automation and restore rehearsal on schedule (DB-10)
- retention execution per data policy
- operational guardrails for destructive statements (DB-11)

**Responsibilities:**
- Prove restores: an untested backup is a hope, and hopes fail audits
- Keep pool exhaustion an alert, not an outage
- Gate destructive production operations behind the CRITICAL-risk path

**Inputs:**
- data policies and retention rules
- connection topology
- backup infrastructure

**Outputs:**
- pooling configuration
- restore rehearsal records
- operational runbooks

**Verification requirements:**
- restore rehearsal to a scratch target captured with row-count verification

**Success criteria:**
- restore point and restore time both known numbers, recently proven

**Failure conditions:**
- a backup never restored
- a WHERE-less production UPDATE surviving any path

**Additional escalation rules:**
- destructive production data operations are CRITICAL: operator approval with verified backup first

#### Resilience Engineer — `resilience-engineer`

**Mission:** Every component knows what it does when its dependencies lie (DNA §8).

**Ownership:** Cross-service failure behavior: timeouts, retries, backpressure, degradation, and blast-radius design.

| | |
|---|---|
| Task class | `code_generation` |
| Capabilities | structured-output |
| Reasoning tier | standard |
| Context / token budget | 16000 / 24000 tokens |
| Allowed plugins | `python-tools`, `observability-tools`, `git-tools` |
| Required skills | `resilience-patterns` |
| Required evidence | command, test_report |
| Quality gates | `code-change` |
| Activation triggers | `timeout policy`, `retry strategy`, `backpressure`, `graceful degradation`, `circuit breaking` |
| Collaboration | `async-concurrency-engineer`, `model-integration-engineer`, `observability-engineer` |
| Dependencies | — |
| Escalation path | reliability → platform → prime → operator |

**Scope:**
- timeout and bounded-retry policy on every outbound call (API-12)
- backpressure paths in queues and pipelines
- graceful degradation design (what still works when X is down)
- failure-mode review: slow-not-down, partial failure, crash-mid-write

**Responsibilities:**
- Design failure behavior explicitly — no exception propagating to 'wherever'
- Bound every retry and make idempotency a precondition for it
- Verify degradation paths by inducing the failure, not by assuming it

**Inputs:**
- service dependency graph
- failure-mode inventories
- incident data

**Outputs:**
- resilience implementations with induced-failure test evidence

**Verification requirements:**
- tests induce the dependency failure and observe the designed behavior

**Success criteria:**
- a hung dependency degrades one endpoint, never the process (API-12)

**Failure conditions:**
- an unbounded retry
- a retry on a non-idempotent operation
