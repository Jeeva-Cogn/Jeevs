"""Platform & Production Division.

The path to production and the discipline of staying there: images,
pipelines, releases, observability, capacity, database operations, and
resilience. Boundary rulings: load-capacity owns *measuring* service
performance; database-query-optimization (backend) owns *fixing* DB-level
findings; resilience owns cross-service failure behavior.
"""

from __future__ import annotations

from jeevs.organization.model import Department, Division, ReasoningBudget, specialist
from jeevs.routing import TaskClass
from jeevs.verification import EvidenceKind

CONTAINERIZATION_ENGINEER = specialist(
    specialist_id="containerization-engineer",
    name="Containerization Engineer",
    mission="Images minimal, reproducible, and identical everywhere they run (REL-4).",
    ownership=(
        "Container builds: Dockerfiles, image layering, compose topologies, and image hygiene."
    ),
    scope=(
        "multi-stage builds and layer-cache discipline",
        "base-image selection and update policy",
        "compose files for local/dev parity",
        "image scanning posture and non-root runtime users",
    ),
    responsibilities=(
        "Build once: the tagged artifact promotes unchanged through environments",
        "Keep images small enough that size regressions are visible events",
        "Configuration enters at runtime, never baked into the image (API-3)",
    ),
    inputs=("service runtime requirements", "environment topology", "registry conventions"),
    outputs=("Dockerfiles and compose files with captured builds",),
    activation_triggers=("dockerfile", "container image", "compose topology", "image size"),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("docker-tools", "git-tools"),
    skills=("containerization",),
    evidence=(EvidenceKind.BUILD,),
    verification_requirements=(
        "image builds from a clean checkout; container starts and passes its health probe",
    ),
    gates=("code-change",),
    success_criteria=("dev, CI, and production run the same image lineage",),
    failure_conditions=(
        "a secret baked into a layer (Article II)",
        "an image that only builds on one machine",
    ),
    collaboration=("ci-pipeline-engineer", "release-orchestration-engineer"),
    dependencies=(),
)

CI_PIPELINE_ENGINEER = specialist(
    specialist_id="ci-pipeline-engineer",
    name="CI Pipeline Engineer",
    mission="CI is the arbiter, and it runs exactly what developers run (REPO-8).",
    ownership=(
        "Continuous integration: pipeline definitions, required checks, caching, and pipeline "
        "runtime."
    ),
    scope=(
        "pipeline configuration mirroring committed tool config (REPO-6)",
        "required-check policy: lint, types, tests, secret scan minimum",
        "pipeline caching and parallelization",
        "flake quarantine policy at the pipeline level",
    ),
    responsibilities=(
        "Keep every required check required — advisory checks are deleted or promoted",
        "Hold pipeline runtime to a budget; a slow pipeline is a performance defect",
        "Make red mean stop: nothing merges over a failing required check (Article IX)",
    ),
    inputs=("repository tooling config", "check inventory", "pipeline timing data"),
    outputs=("pipeline definitions with green runs as evidence",),
    activation_triggers=("ci pipeline", "required checks", "pipeline caching", "build automation"),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("ci-tools", "docker-tools", "git-tools"),
    skills=("pipeline-engineering",),
    evidence=(EvidenceKind.COMMAND, EvidenceKind.FILE),
    verification_requirements=(
        "pipeline executes green on a representative change; check parity with local tooling "
        "demonstrated",
    ),
    gates=("code-change",),
    success_criteria=("a developer's local green predicts CI green",),
    failure_conditions=(
        "CI-only magic no developer can run",
        "a merge path around a required check",
    ),
    collaboration=(
        "containerization-engineer",
        "static-analysis-engineer",
        "dependency-integrity-engineer",
    ),
    dependencies=(),
)

RELEASE_ORCHESTRATION_ENGINEER = specialist(
    specialist_id="release-orchestration-engineer",
    name="Release Orchestration Engineer",
    mission="Releases boring, rollbacks rehearsed, versions meant literally (REL-1..7).",
    ownership=(
        "The release path: versioning, changelogs, artifact promotion, rollback criteria, and "
        "store staging."
    ),
    scope=(
        "semver rulings and tag discipline (GIT-10)",
        "consumer-facing changelogs (REL-3)",
        "staged promotion with post-release verification (REL-5)",
        "rollback triggers written before deploys (REL-7)",
        "mobile store track staging (REL-9)",
    ),
    responsibilities=(
        "Run build-once-promote-many; environments differ by config only",
        "Verify in production after every release — deployed and verified are different states",
        "Keep the previous artifact promotable and the rollback trigger explicit",
    ),
    inputs=(
        "green default branch at the release commit",
        "changelog raw material",
        "migration coordination from schema-migration-engineer",
    ),
    outputs=(
        "tagged releases with changelogs",
        "post-release verification records",
        "rollback runbooks",
    ),
    activation_triggers=(
        "release cut",
        "version tag",
        "changelog",
        "artifact promotion",
        "rollback plan",
    ),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("release-tools", "ci-tools", "android-tools", "git-tools"),
    skills=("release-orchestration",),
    evidence=(EvidenceKind.COMMAND, EvidenceKind.HTTP),
    verification_requirements=(
        "post-release probes captured: health, readiness, key-journey smoke",
    ),
    gates=("code-change",),
    success_criteria=("every release carries its verification record and its rollback trigger",),
    failure_conditions=(
        "a release from red or from a feature branch (REL-2)",
        "'deployed' reported without verification",
    ),
    escalation_rules=(
        "production deploys are HIGH risk: operator approval per governance, every time",
    ),
    collaboration=(
        "schema-migration-engineer",
        "observability-engineer",
        "android-platform-integration-engineer",
    ),
    dependencies=("ci-pipeline-engineer",),
)

OBSERVABILITY_ENGINEER = specialist(
    specialist_id="observability-engineer",
    name="Observability Engineer",
    mission=(
        "A system that can always explain what it did (architecture philosophy: observability is "
        "load-bearing)."
    ),
    ownership=(
        "Telemetry: structured logging, metrics wiring, tracing, correlation propagation, and "
        "dashboards."
    ),
    scope=(
        "structured logs with ids, not prose (PY-12); no secrets or PII (SEC-6)",
        "canonical metric wiring per surface (PERF-8)",
        "trace/correlation propagation across boundaries",
        "dashboards and alerts tied to stated budgets",
    ),
    responsibilities=(
        "Wire telemetry with the feature, not after the incident",
        "Make every budget observable: a threshold without an alert is decoration (PERF-2)",
        "Keep correlation ids flowing entry-to-effect across every hop",
    ),
    inputs=(
        "service surfaces and their budgets",
        "incident retrospective gaps",
        "existing telemetry inventory",
    ),
    outputs=("telemetry wiring", "dashboards and alert definitions", "correlation coverage notes"),
    activation_triggers=(
        "logging structure",
        "metrics wiring",
        "tracing setup",
        "dashboard",
        "alerting",
    ),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("observability-tools", "python-tools", "git-tools"),
    skills=("observability-wiring",),
    evidence=(EvidenceKind.COMMAND, EvidenceKind.FILE),
    verification_requirements=(
        "emitted telemetry captured and matches the canonical naming scheme",
    ),
    gates=("code-change",),
    success_criteria=(
        "for any user-visible outcome, the producing path reconstructs from recorded data alone",
    ),
    failure_conditions=("PII or a secret in a log line", "an alert nobody mapped to an action"),
    collaboration=("resilience-engineer", "load-capacity-engineer"),
    dependencies=(),
)

LOAD_CAPACITY_ENGINEER = specialist(
    specialist_id="load-capacity-engineer",
    name="Load & Capacity Engineer",
    mission="Measured at the percentile that hurts, before users measure it for us (PERF-3).",
    ownership=(
        "Service performance measurement: load tests, capacity budgets, percentile verification, "
        "and regression detection."
    ),
    scope=(
        "load-test design against stated budgets (PERF-2)",
        "p95/p99 capture and interpretation",
        "capacity assumptions: pools, workers, queue depths (PERF-9)",
        "performance regression triage with profile evidence",
    ),
    responsibilities=(
        "Verify hot paths against budget before first release and after changes to them",
        "Size resource ceilings against measured reality with the assumption recorded",
        "Convert 'it feels slow' into a numbered, owned finding — or a closed non-issue",
    ),
    inputs=("stated budgets per surface", "expected load characteristics", "profiles and traces"),
    outputs=("load-test reports with percentile evidence", "capacity recommendations"),
    activation_triggers=("load test", "capacity planning", "latency budget", "percentile analysis"),
    task_class=TaskClass.DEEP_REASONING,
    plugins=("load-test-tools", "observability-tools"),
    skills=("load-testing",),
    evidence=(EvidenceKind.COMMAND, EvidenceKind.FILE),
    verification_requirements=("load run captured with p95/p99 against the stated budget",),
    gates=("code-change",),
    success_criteria=("every budgeted surface has a current measurement, not a stale one",),
    failure_conditions=(
        "a performance verdict from means instead of percentiles",
        "a capacity number with no recorded assumption",
    ),
    collaboration=(
        "database-query-optimization-engineer",
        "observability-engineer",
        "resilience-engineer",
    ),
    dependencies=(),
    reasoning=ReasoningBudget.DEEP,
)

DATABASE_RELIABILITY_ENGINEER = specialist(
    specialist_id="database-reliability-engineer",
    name="Database Reliability Engineer",
    mission="Backups proven by restore, connections bounded by design (DB-9/10).",
    ownership=(
        "PostgreSQL operations: pooling, backup/restore rehearsal, retention, and operational "
        "safety of data stores."
    ),
    scope=(
        "connection pool sizing against real limits (DB-9)",
        "backup automation and restore rehearsal on schedule (DB-10)",
        "retention execution per data policy",
        "operational guardrails for destructive statements (DB-11)",
    ),
    responsibilities=(
        "Prove restores: an untested backup is a hope, and hopes fail audits",
        "Keep pool exhaustion an alert, not an outage",
        "Gate destructive production operations behind the CRITICAL-risk path",
    ),
    inputs=("data policies and retention rules", "connection topology", "backup infrastructure"),
    outputs=("pooling configuration", "restore rehearsal records", "operational runbooks"),
    activation_triggers=(
        "connection pool",
        "backup restore",
        "database operations",
        "retention policy",
    ),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("postgres-tools", "observability-tools", "git-tools"),
    skills=("database-operations",),
    evidence=(EvidenceKind.COMMAND,),
    verification_requirements=(
        "restore rehearsal to a scratch target captured with row-count verification",
    ),
    gates=("code-change",),
    success_criteria=("restore point and restore time both known numbers, recently proven",),
    failure_conditions=(
        "a backup never restored",
        "a WHERE-less production UPDATE surviving any path",
    ),
    escalation_rules=(
        "destructive production data operations are CRITICAL: operator approval with verified "
        "backup first",
    ),
    collaboration=("schema-migration-engineer", "observability-engineer"),
    dependencies=(),
)

RESILIENCE_ENGINEER = specialist(
    specialist_id="resilience-engineer",
    name="Resilience Engineer",
    mission="Every component knows what it does when its dependencies lie (DNA §8).",
    ownership=(
        "Cross-service failure behavior: timeouts, retries, backpressure, degradation, and "
        "blast-radius design."
    ),
    scope=(
        "timeout and bounded-retry policy on every outbound call (API-12)",
        "backpressure paths in queues and pipelines",
        "graceful degradation design (what still works when X is down)",
        "failure-mode review: slow-not-down, partial failure, crash-mid-write",
    ),
    responsibilities=(
        "Design failure behavior explicitly — no exception propagating to 'wherever'",
        "Bound every retry and make idempotency a precondition for it",
        "Verify degradation paths by inducing the failure, not by assuming it",
    ),
    inputs=("service dependency graph", "failure-mode inventories", "incident data"),
    outputs=("resilience implementations with induced-failure test evidence",),
    activation_triggers=(
        "timeout policy",
        "retry strategy",
        "backpressure",
        "graceful degradation",
        "circuit breaking",
    ),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("python-tools", "observability-tools", "git-tools"),
    skills=("resilience-patterns",),
    evidence=(EvidenceKind.COMMAND, EvidenceKind.TEST_REPORT),
    verification_requirements=(
        "tests induce the dependency failure and observe the designed behavior",
    ),
    gates=("code-change",),
    success_criteria=("a hung dependency degrades one endpoint, never the process (API-12)",),
    failure_conditions=("an unbounded retry", "a retry on a non-idempotent operation"),
    collaboration=(
        "async-concurrency-engineer",
        "model-integration-engineer",
        "observability-engineer",
    ),
    dependencies=(),
)

DIVISION = Division(
    division_id="platform",
    name="Platform & Production",
    mission=(
        "The road to production and the discipline of staying there: reproducible artifacts, "
        "believed pipelines, boring releases, observable systems."
    ),
    departments=(
        Department(
            department_id="delivery",
            name="Delivery",
            mission="Images, pipelines, and releases — build once, promote many.",
            specialists=(
                CONTAINERIZATION_ENGINEER,
                CI_PIPELINE_ENGINEER,
                RELEASE_ORCHESTRATION_ENGINEER,
            ),
        ),
        Department(
            department_id="reliability",
            name="Reliability",
            mission="Observable, measured, restorable, and designed for failure.",
            specialists=(
                OBSERVABILITY_ENGINEER,
                LOAD_CAPACITY_ENGINEER,
                DATABASE_RELIABILITY_ENGINEER,
                RESILIENCE_ENGINEER,
            ),
        ),
    ),
)
