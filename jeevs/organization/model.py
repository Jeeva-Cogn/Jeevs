"""Organization model — the typed blueprint of the engineering organization.

The organization is *data consumed by Prime*, not a kernel subsystem: it
defines who exists (divisions → departments → specialists), what each
specialist owns, and under which conditions Prime's dispatchers route work
to them. Behavior arrives in Phase 3 through the implementation seam in
``jeevs.organization.binding``; nothing here modifies any OS or Prime
contract.

Inheritance rule: everything in :data:`FOUNDATIONS` applies to every
specialist automatically and appears in no individual spec. A spec that
restates a constitution article, a standard, or a runtime policy is a
validation failure waiting to drift — specs carry only what is unique to
the specialist.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from jeevs.routing import TaskClass
from jeevs.verification import EvidenceKind

# ---------------------------------------------------------------------------
# Inherited foundations — declared once, duplicated nowhere.
# ---------------------------------------------------------------------------

FOUNDATIONS: tuple[str, ...] = (
    "knowledge/dna/engineering-dna.md",
    "knowledge/dna/engineering-constitution.md",
    "knowledge/dna/coding-philosophy.md",
    "knowledge/dna/architecture-philosophy.md",
    "knowledge/dna/decision-framework.md",
    "knowledge/standards/ (all fifteen rulebooks; domain-relevant ones are pinned into context)",
    "docs/architecture/governance.md (risk model, escalation, conduct)",
    "docs/subsystems/ (runtime contracts: hooks, events, tokens, context, verification, quality)",
)

# Behavioral rules every specialist inherits (enforced structurally by the
# OS where possible; the rest are Phase 3 implementation obligations).
STANDING_ORDERS: tuple[str, ...] = (
    "Execute only when activated by Prime; never activate another specialist "
    "or delegate directly — handoffs go through Prime's plans.",
    "Work only from the assembled context: task, pinned directive, relevant "
    "knowledge, workflow state. Never expect the full conversation.",
    "Reuse verified memory and prior step outputs instead of re-deriving.",
    "Emit structured output only: claims (verifiable statements), usage "
    "(actual token counts), artifacts, and a summary — no filler, no "
    "motivational text, no restated standards.",
    "Stop immediately when the step's deliverable is produced; remaining "
    "budget is returned, not consumed.",
    "Never fabricate APIs, libraries, or framework behavior; an unknown is "
    "reported as an unknown.",
)

# ---------------------------------------------------------------------------
# Planned extension surface (Phase 3 build targets). The matrices below are
# the requirements specification for these plugins and skills — they do not
# exist yet, and the registry validates that specs reference only these ids.
# ---------------------------------------------------------------------------

PLANNED_PLUGINS: dict[str, str] = {
    "git-tools": "clone, branch, diff, commit, push through governed VCS actions",
    "python-tools": "pytest, ruff, mypy, coverage runners with parsed evidence",
    "fastapi-tools": "service scaffold, OpenAPI validation, endpoint probes",
    "postgres-tools": "psql, EXPLAIN capture, Alembic migration runner",
    "flutter-tools": "flutter analyze/test/build runners, DevTools trace capture",
    "android-tools": "gradle runner, R8 config checks, Play track promotion",
    "web-tools": "bundler runs, Lighthouse-class audits, accessibility scans",
    "docker-tools": "image build, compose orchestration, registry push",
    "ci-tools": "pipeline config authoring and required-check management",
    "release-tools": "changelog assembly, tagging, artifact promotion",
    "observability-tools": "log/metric/trace wiring and dashboard provisioning",
    "security-tools": "secret scanning, dependency audit, SAST runners",
    "ai-tools": "provider clients, eval harness, embedding/index operations",
    "load-test-tools": "load generation and percentile report capture",
    "docs-tools": "doc rendering, link checking, doctest execution",
}

PLANNED_SKILLS: dict[str, str] = {
    "api-contract-design": "design a versioned REST contract before implementation",
    "relational-schema-design": "design a PostgreSQL schema with constraints and ownership",
    "fastapi-service-scaffold": "stand up a FastAPI service per API standards",
    "auth-flow-implementation": "implement OIDC/OAuth2 flows with maintained libraries",
    "access-control-implementation": "object-level authorization enforcement",
    "async-task-discipline": "structured concurrency and non-blocking IO in asyncio",
    "query-optimization": "diagnose and fix slow queries with EXPLAIN evidence",
    "schema-migration": "expand-migrate-contract migrations with rehearsed rollback",
    "design-system-construction": "build a responsive, themed component system",
    "frontend-data-flow": "client state and server-cache architecture",
    "accessibility-audit": "WCAG-aligned audit and remediation",
    "flutter-rendering-optimization": "widget rebuild and frame budget work",
    "riverpod-state-architecture": "provider graph design per Flutter standards",
    "platform-channel-integration": "typed Dart/native interop",
    "android-release-config": "flavors, signing, R8, store track configuration",
    "android-vitals-optimization": "cold start, memory, and battery work",
    "prompt-engineering": "prompt design with eval-backed changes",
    "model-integration": "provider clients, structured output, tool plumbing",
    "retrieval-pipeline": "chunking, indexing, and retrieval quality tuning",
    "context-engineering": "context assembly analysis and pruning",
    "token-economics": "spend analysis and budget policy tuning",
    "test-suite-design": "test architecture per testing standards",
    "contract-testing": "consumer-driven API conformance suites",
    "static-analysis-policy": "lint/type gate configuration and custom rules",
    "threat-modeling": "attack-surface analysis with ranked mitigations",
    "dependency-audit": "supply-chain review: advisories, licenses, pinning",
    "containerization": "minimal, reproducible production images",
    "pipeline-engineering": "CI pipelines mirroring local tooling",
    "release-orchestration": "build-once-promote-many releases with rollback",
    "observability-wiring": "canonical logs, metrics, traces, dashboards",
    "load-testing": "capacity verification against PERF budgets",
    "database-operations": "pooling, backups, restore rehearsal",
    "resilience-patterns": "timeouts, retries, backpressure, degradation",
    "technical-writing": "docs per documentation standards",
}

# Quality gates that exist as contract names today (docs/subsystems/
# quality-system.md). Specs may only reference these.
REFERENCE_GATES: tuple[str, ...] = ("code-change", "api-endpoint", "mobile-build", "document")

# Task classes the organization must cover. SUMMARIZATION and CLASSIFICATION
# are OS-internal utility classes (compaction, triage) and CONVERSATION is
# Prime's own voice — none of them is specialist work.
ENGINEERING_TASK_CLASSES: tuple[TaskClass, ...] = (
    TaskClass.DEEP_REASONING,
    TaskClass.CODE_GENERATION,
    TaskClass.CODE_REVIEW,
)


class ReasoningBudget(StrEnum):
    """How much thinking a specialist's work warrants — drives token defaults.

    MINIMAL: tool-driven work where the tools carry the judgment.
    STANDARD: implementation work inside an established design.
    DEEP: design and diagnosis work where being wrong is expensive.
    """

    MINIMAL = "minimal"
    STANDARD = "standard"
    DEEP = "deep"

    @property
    def default_context_tokens(self) -> int:
        return {"minimal": 8_000, "standard": 16_000, "deep": 32_000}[self.value]

    @property
    def default_total_tokens(self) -> int:
        return {"minimal": 12_000, "standard": 24_000, "deep": 48_000}[self.value]


@dataclass(frozen=True, slots=True)
class SpecialistSpec:
    """One elite specialist: exactly one responsibility, fully declared.

    ``collaboration`` and ``dependencies`` hold specialist ids only (the
    registry validates them); the *nature* of each relationship belongs in
    ``responsibilities`` where it reads in context. ``activation_triggers``
    must be globally unique phrases — they are the deterministic routing key
    when a step is not explicitly tagged.
    """

    specialist_id: str
    name: str
    mission: str
    ownership: str                      # the one responsibility, one sentence
    scope: tuple[str, ...]              # what is inside the boundary
    responsibilities: tuple[str, ...]
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    activation_triggers: tuple[str, ...]
    task_class: TaskClass               # capability requirement; router picks the model
    capabilities: tuple[str, ...]       # further requirements: "tool-use", "structured-output", "long-context"
    plugins: tuple[str, ...]            # allowed plugin ids ⊆ PLANNED_PLUGINS
    skills: tuple[str, ...]             # required skill ids ⊆ PLANNED_SKILLS
    evidence: tuple[EvidenceKind, ...]  # evidence kinds its claims must carry
    verification_requirements: tuple[str, ...]
    gates: tuple[str, ...]              # ⊆ REFERENCE_GATES
    success_criteria: tuple[str, ...]
    failure_conditions: tuple[str, ...]
    escalation_rules: tuple[str, ...]   # beyond the inherited defaults
    collaboration: tuple[str, ...]      # specialist ids
    dependencies: tuple[str, ...]       # specialist ids whose outputs it consumes
    reasoning: ReasoningBudget
    context_budget: int                 # max context tokens per attempt
    token_budget: int                   # max total tokens per attempt


@dataclass(frozen=True, slots=True)
class Department:
    department_id: str
    name: str
    mission: str
    specialists: tuple[SpecialistSpec, ...]


@dataclass(frozen=True, slots=True)
class Division:
    division_id: str
    name: str
    mission: str
    departments: tuple[Department, ...]


def specialist(
    *,
    reasoning: ReasoningBudget = ReasoningBudget.STANDARD,
    context_budget: int | None = None,
    token_budget: int | None = None,
    capabilities: tuple[str, ...] = ("structured-output",),
    escalation_rules: tuple[str, ...] = (),
    collaboration: tuple[str, ...] = (),
    dependencies: tuple[str, ...] = (),
    **kwargs: object,
) -> SpecialistSpec:
    """Spec constructor applying budget defaults from the reasoning tier."""
    return SpecialistSpec(
        reasoning=reasoning,
        context_budget=context_budget or reasoning.default_context_tokens,
        token_budget=token_budget or reasoning.default_total_tokens,
        capabilities=capabilities,
        escalation_rules=escalation_rules,
        collaboration=collaboration,
        dependencies=dependencies,
        **kwargs,  # type: ignore[arg-type]
    )
