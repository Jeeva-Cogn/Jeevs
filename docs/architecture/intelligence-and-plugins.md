# Engineering Intelligence & Plugin Runtime

**Packages:** `jeevs/plugins/` (runtime — additive to the Phase 1 plugin
system) and `jeevs/intelligence/` (the operational intelligence layer).
Neither is a kernel subsystem; both plug into public seams. **It observes,
measures, optimizes, and advises — it never controls. Prime remains the
only orchestrator.**

## Plugin runtime

```mermaid
flowchart LR
    S[Specialist procedure] --> K[CapabilityKit<br/>from runtime.kit_for]
    K --> G[_GovernedCapability proxy]
    G --> H{PRE_TOOL_USE hooks<br/>actor + plugin + method}
    H -- blocked --> B[failed ToolRun +<br/>health observation]
    H -- allowed --> I[plugin implementation]
    I --> P[providers: filesystem / terminal /<br/>git / python / docker / …]
    I --> T[timed, recorded in HealthTracker]
```

- **Registries**: plugin, capability (provided methods validated against
  the capability interfaces), dependency (register dependencies first),
  version, compatibility, and **permission — the organization's plugin
  matrix verbatim**: one source of truth, no second table.
- **Governance is in the dispatch path**: every call passes the fail-closed
  `PRE_TOOL_USE` chain carrying the specialist actor; a blocked or faulting
  call becomes a failed `ToolRun` plus a health observation — isolation by
  construction, and a plugin can never orchestrate, reach Prime, or reach
  another plugin except through declared dependencies.
- **Health**: availability, calls, failures, retries, mean/max latency,
  success rate, and a coarse reliability verdict per plugin — computed from
  observations, not self-reported.

### Providers: real where verifiable

Twenty provider interfaces (`interfaces.py`) cover GitHub, Git, filesystem,
Docker, browser, Python, terminal, FastAPI, Flutter, Android, PostgreSQL,
Supabase, Firebase, AWS, Azure, Google Cloud, MCP, Claude Code, artifact
storage, and CI/CD. Real implementations exist exactly where they can be
locally verified — `WorkspaceFilesystem` (workspace-jailed),
`LocalTerminal` (argument vectors only, timeout, bounded output),
`LocalGit`, `PythonToolchain`, `DockerCli` (health reflects daemon
absence), `LocalArtifactStore` — each exercised by real subprocess/
filesystem tests. Cloud and remote providers are contracts with test
fakes until their credentials and environments exist: a protocol is a
deliverable; untestable "real" code is not.

## Engineering intelligence

```mermaid
flowchart TD
    BUS[Event bus — public seam] --> C[IntelligenceCollector]
    PRIME[Concluded directives] --> C
    HEALTH[Plugin health snapshot] --> A
    LIB[Skill library] --> A
    C --> O[ObservationStore<br/>versioned Step/Directive records]
    O --> A[AnalyticsEngine]
    A --> D[Dashboard — render_dashboard]
    A --> IMP[ImprovementPipeline]
    IMP -->|approval-gated proposals| OP[Operator review]
```

**Resource intelligence** replaces bare token accounting:
`StepObservation` carries token/context/reasoning/latency/execution budget
readings (plus memory as the store backend lands), model, skills, plugin
calls, gate outcomes — all schema-versioned (`RECORD_VERSION`). Collection
is observation-only: bus subscription plus read access to concluded
directives; a collector failure loses a dashboard, never work.

**Analytics** answers the operational questions from data (each a tested
method): top token consumers, slowest and costliest workflows, budget
exceedances, gate rejection rates, standards cited in failures (rule-id
extraction), clarification rates, collaboration pairs, skill usage /
unused / outdated-but-used, plugin failure rates, model spend, and the
context-reuse signal available today (skill-backed steps; item-level reuse
lands when assembly inventories are ingested — stated, not faked).
`render_dashboard` covers all nine analytics areas; empty sections say
"no data yet".

## Self-improvement: approval-gated, never automatic

```
completed project → lessons (each with evidence) → engineering review
→ APPROVAL (never Prime, never the intelligence layer — SelfApprovalError)
→ update proposals (target, rationale, version increment computed from the
  live version) → human applies through normal review
```

The pipeline's terminal artifact is a *proposal object*. It has no write
access to `knowledge/` or `skills/` — a test asserts the module contains no
file-writing code at all. Version increments are computed (`next_version`:
minor for guidance changes, patch for corrections), and every lifecycle
transition is validated and recorded.

## Validation

18 new tests: runtime registration negatives (duplicates, unplanned ids,
undeclared methods, missing dependencies), permission scoping, governance
blocking with actor attribution, fault containment, health snapshots; real
provider tests (jail escapes, exit codes, timeouts, a real git
init-stage-commit, artifact round-trip); live collection from a real
directive through Prime + specialist executors with the analytics answers
asserted; dashboard rendering; and the improvement lifecycle including
self-approval rejection and the no-automatic-writes proof. Full suite: 145.
