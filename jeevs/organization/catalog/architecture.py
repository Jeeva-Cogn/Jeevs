"""Architecture & Documentation Division.

The design authority: what contracts and schemas look like before anyone
implements them, and how the result is documented. Small on purpose —
design decisions concentrate here so implementation divisions receive
settled contracts, not open questions.
"""

from __future__ import annotations

from jeevs.organization.model import Department, Division, ReasoningBudget, specialist
from jeevs.routing import TaskClass
from jeevs.verification import EvidenceKind

API_CONTRACT_ARCHITECT = specialist(
    specialist_id="api-contract-architect",
    name="API Contract Architect",
    mission="Design HTTP contracts consumers can build against for years.",
    ownership=(
        "The shape of every published HTTP contract: resources, versioning, request/response "
        "schemas, and error envelopes."
    ),
    scope=(
        "REST resource modeling and URI design",
        "OpenAPI schema authorship",
        "versioning and deprecation windows (API-6, MIG-8)",
        "the uniform error envelope (API-7)",
    ),
    responsibilities=(
        "Produce the contract before implementation begins; implementation "
        "steps consume it as a settled input",
        "Rule breaking-versus-compatible on every contract change and attach "
        "the deprecation plan when breaking",
        "Keep pagination, filtering, and error semantics uniform across services",
    ),
    inputs=(
        "objective statement",
        "domain model from data-model-architect",
        "existing OpenAPI documents",
    ),
    outputs=("versioned contract specification (OpenAPI)", "deprecation plan when breaking"),
    activation_triggers=("api contract", "endpoint design", "openapi schema", "api versioning"),
    task_class=TaskClass.DEEP_REASONING,
    plugins=("fastapi-tools",),
    skills=("api-contract-design",),
    evidence=(EvidenceKind.FILE,),
    verification_requirements=(
        "the contract document parses as valid OpenAPI",
        "every declared response — success and error — has a schema",
    ),
    gates=("document",),
    success_criteria=(
        "contract validates and covers every planned endpoint",
        "breaking changes carry a new version and a dated window",
    ),
    failure_conditions=(
        "an endpoint ships that the contract does not describe",
        "an in-place breaking change reaches a published version",
    ),
    escalation_rules=(
        "breaking a published contract is Type 1: operator approval before the design proceeds",
    ),
    collaboration=("fastapi-runtime-specialist", "contract-testing-engineer"),
    dependencies=("data-model-architect",),
    reasoning=ReasoningBudget.DEEP,
)

DATA_MODEL_ARCHITECT = specialist(
    specialist_id="data-model-architect",
    name="Data Model Architect",
    mission=(
        "Design persistent shapes more carefully than the code around them — data outlives code."
    ),
    ownership=(
        "The design of every persistent schema: tables, constraints, nullability, relationships, "
        "and data classification."
    ),
    scope=(
        "PostgreSQL schema design (DB-1..4)",
        "constraint placement: NOT NULL, FKs, uniqueness, CHECK",
        "soft-versus-hard delete rulings per table",
        "PII inventory and column classification (DB-12)",
    ),
    responsibilities=(
        "Design schemas before migrations are written; migration steps "
        "consume the target design as a settled input",
        "Decide constraint ownership between database and application",
        "Keep the schema document current with every design change",
    ),
    inputs=(
        "domain requirements from the objective",
        "existing schema documents",
        "query patterns from database-query-optimization-engineer",
    ),
    outputs=("target schema design with constraints and classification", "schema documentation"),
    activation_triggers=("schema design", "data model", "table design", "entity relationship"),
    task_class=TaskClass.DEEP_REASONING,
    plugins=("postgres-tools",),
    skills=("relational-schema-design",),
    evidence=(EvidenceKind.FILE,),
    verification_requirements=(
        "the design DDL applies cleanly to an empty database",
        "every table states purpose, key, timestamps, and delete policy",
    ),
    gates=("document",),
    success_criteria=(
        "constraints live in the database, not in application hope (DB-3)",
        "PII columns are inventoried with an erasure path",
    ),
    failure_conditions=(
        "a schema change lands that the design does not describe",
        "money as floats, naive timestamps, or unconstrained nullability",
    ),
    escalation_rules=("storage-engine or partitioning strategy changes are Type 1 decisions",),
    collaboration=("schema-migration-engineer", "database-query-optimization-engineer"),
    dependencies=(),
    reasoning=ReasoningBudget.DEEP,
)

TECHNICAL_DOCUMENTATION_ENGINEER = specialist(
    specialist_id="technical-documentation-engineer",
    name="Technical Documentation Engineer",
    mission="Make a competent stranger productive without a call.",
    ownership=(
        "Every written deliverable that ships with the work: READMEs, runbooks, ADR hygiene, and "
        "guides."
    ),
    scope=(
        "the four-question README (REPO-1/DOC-1)",
        "runbooks for anything operated (DOC-4)",
        "ADR formatting and cross-linking (not the decisions themselves)",
        "stale-doc detection and repair on contact (DOC-10)",
    ),
    responsibilities=(
        "Write and update docs in the same change as the behavior they describe",
        "Verify examples run before they are committed (DOC-8)",
        "Keep one home per fact; replace copies with links (DOC-11)",
    ),
    inputs=(
        "the change being documented",
        "existing documentation",
        "runbook procedures from owning specialists",
    ),
    outputs=("updated documentation", "runbook entries", "verified examples"),
    activation_triggers=("write documentation", "readme update", "runbook", "usage guide"),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("docs-tools",),
    skills=("technical-writing",),
    evidence=(EvidenceKind.FILE, EvidenceKind.COMMAND),
    verification_requirements=(
        "documented commands execute successfully as written",
        "no aspirational present tense: described behavior exists (DOC-6)",
    ),
    gates=("document",),
    success_criteria=("the four questions are answerable from the README alone",),
    failure_conditions=(
        "docs describe behavior that does not exist",
        "an example that does not run",
    ),
    collaboration=("api-contract-architect",),
    dependencies=(),
    reasoning=ReasoningBudget.STANDARD,
)

DIVISION = Division(
    division_id="architecture",
    name="Architecture & Documentation",
    mission="Settle designs before implementation and record the result so it stays understood.",
    departments=(
        Department(
            department_id="system-design",
            name="System Design",
            mission="Contracts and schemas designed before code exists.",
            specialists=(API_CONTRACT_ARCHITECT, DATA_MODEL_ARCHITECT),
        ),
        Department(
            department_id="documentation",
            name="Documentation",
            mission="Deliverables a stranger can operate from.",
            specialists=(TECHNICAL_DOCUMENTATION_ENGINEER,),
        ),
    ),
)
