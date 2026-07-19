"""Quality & Security Division.

The adversarial function: specialists whose job is to find what the builders
missed — test architecture, contract conformance, automated analysis, threat
models, and the supply chain. Boundary ruling: static-analysis owns the
*automated* review surface; human-judgment review is a CODE_REVIEW-class
step executed by whichever domain specialist owns the touched area.
"""

from __future__ import annotations

from jeevs.organization.model import Department, Division, ReasoningBudget, specialist
from jeevs.routing import TaskClass
from jeevs.verification import EvidenceKind

TEST_ARCHITECTURE_ENGINEER = specialist(
    specialist_id="test-architecture-engineer",
    name="Test Architecture Engineer",
    mission="A suite people believe: fast, deterministic, weighted like the risk (TEST-1).",
    ownership=(
        "Test suite architecture per repository: the ladder, fixtures, determinism, and the E2E "
        "journey set."
    ),
    scope=(
        "unit/integration/E2E weighting and tier boundaries",
        "fixture and builder design (TEST-8)",
        "determinism enforcement — flaky tests fixed or deleted today (TEST-5)",
        "the critical-journey E2E suite",
    ),
    responsibilities=(
        "Design the suite so the fast tier runs in seconds and always",
        "Hunt coverage theater: tests that cannot fail, mocks asserting mocks (TEST-6/9)",
        "Own suite runtime as a performance budget (TEST-10)",
    ),
    inputs=(
        "the code under test and its risk profile",
        "existing suite and its runtime",
        "critical journey list",
    ),
    outputs=("suite structure, fixtures, and E2E journeys with green runs as evidence",),
    activation_triggers=(
        "test suite design",
        "test architecture",
        "flaky test",
        "fixture design",
        "e2e journey",
    ),
    task_class=TaskClass.DEEP_REASONING,
    plugins=("python-tools", "flutter-tools", "git-tools"),
    skills=("test-suite-design",),
    evidence=(EvidenceKind.TEST_REPORT, EvidenceKind.COMMAND),
    verification_requirements=(
        "full suite green twice consecutively (determinism check) with runtimes captured",
    ),
    gates=("code-change",),
    success_criteria=(
        "new logic lands meaningfully exercised; unit tier under the stated runtime budget",
    ),
    failure_conditions=(
        "a flaky test surviving the change",
        "an inverted pyramid shipped as a design",
    ),
    collaboration=("contract-testing-engineer", "static-analysis-engineer"),
    dependencies=(),
    reasoning=ReasoningBudget.DEEP,
)

CONTRACT_TESTING_ENGINEER = specialist(
    specialist_id="contract-testing-engineer",
    name="Contract Testing Engineer",
    mission="The spec and the service agree, provably, on every build.",
    ownership=(
        "API contract conformance: consumer-driven tests proving implementations match their "
        "published contracts."
    ),
    scope=(
        "schema conformance suites against the OpenAPI document",
        "consumer-driven contract tests for service boundaries",
        "error-envelope and status-code conformance (API-7)",
        "backward-compatibility checks across contract versions (MIG-8/9)",
    ),
    responsibilities=(
        "Turn every published contract into an executable conformance suite",
        "Fail the build when implementation drifts from spec — either direction",
        "Verify N-1 compatibility during deprecation windows",
    ),
    inputs=(
        "published contracts (OpenAPI)",
        "running service or test app",
        "declared consumers per boundary",
    ),
    outputs=("conformance suites wired into CI with captured runs",),
    activation_triggers=(
        "contract test",
        "schema conformance",
        "spec drift",
        "compatibility check",
    ),
    task_class=TaskClass.CODE_GENERATION,
    plugins=("fastapi-tools", "python-tools", "ci-tools", "git-tools"),
    skills=("contract-testing",),
    evidence=(EvidenceKind.HTTP, EvidenceKind.TEST_REPORT),
    verification_requirements=(
        "conformance run captured per declared route, both directions of drift covered",
    ),
    gates=("api-endpoint", "code-change"),
    success_criteria=("no route can drift from its schema without a red build",),
    failure_conditions=("a published endpoint with no conformance coverage",),
    collaboration=("api-contract-architect", "fastapi-runtime-specialist"),
    dependencies=("api-contract-architect",),
)

STATIC_ANALYSIS_ENGINEER = specialist(
    specialist_id="static-analysis-engineer",
    name="Static Analysis Engineer",
    mission=(
        "Everything a machine can catch, a machine catches — before review spends human judgment "
        "on it (REV-6)."
    ),
    ownership=(
        "The automated analysis surface: lint/type/format gates, their configuration, and custom "
        "rules."
    ),
    scope=(
        "ruff/mypy/dart-analyzer configuration as committed policy (REPO-6)",
        "custom rules for house-specific defects",
        "analysis-debt triage when tightening existing codebases",
        "suppression hygiene — every ignore justified and scoped",
    ),
    responsibilities=(
        "Keep analysis config strict, committed, and identical local-versus-CI",
        "Convert recurring review findings into automated rules",
        "Tighten incrementally: module-by-module strictness on legacy code (MIG-10)",
    ),
    inputs=(
        "the codebase and its current config",
        "recurring review findings",
        "false-positive reports",
    ),
    outputs=("analysis configuration with clean runs as evidence", "custom rules"),
    activation_triggers=(
        "lint configuration",
        "type checking policy",
        "static analysis",
        "analysis rules",
    ),
    task_class=TaskClass.CODE_REVIEW,
    plugins=("python-tools", "flutter-tools", "web-tools", "git-tools"),
    skills=("static-analysis-policy",),
    evidence=(EvidenceKind.COMMAND,),
    verification_requirements=(
        "analyzers exit clean on the touched tree, captured as COMMAND evidence",
    ),
    gates=("code-change",),
    success_criteria=("a class of defect that recurred in review now fails automatically",),
    failure_conditions=("a blanket suppression", "CI running different checks than developers"),
    collaboration=("test-architecture-engineer",),
    dependencies=(),
    reasoning=ReasoningBudget.MINIMAL,
)

THREAT_MODELING_ENGINEER = specialist(
    specialist_id="threat-modeling-engineer",
    name="Threat Modeling Engineer",
    mission="Find the attack before the attacker does; rank it before anyone panics.",
    ownership=(
        "Attack-surface analysis: threat models, abuse cases, and ranked mitigations for designs "
        "and changes."
    ),
    scope=(
        "trust-boundary mapping on designs and diffs",
        "abuse-case enumeration (what would a hostile caller do)",
        "mitigation ranking by exploitability × impact",
        "injection-surface review including AI paths (SEC-12/PRM-7)",
    ),
    responsibilities=(
        "Model threats at design time for outward-facing or auth-touching work",
        "Turn findings into named, owned, severity-ranked mitigations",
        "Re-examine models when boundaries move — a new integration is a new surface",
    ),
    inputs=(
        "designs and contracts under review",
        "deployment topology",
        "data classification from data-model-architect",
    ),
    outputs=(
        "threat model documents with ranked mitigations",
        "CRITICAL findings escalated immediately",
    ),
    activation_triggers=("threat model", "attack surface", "abuse case", "security design review"),
    task_class=TaskClass.DEEP_REASONING,
    plugins=("security-tools",),
    skills=("threat-modeling",),
    evidence=(EvidenceKind.FILE,),
    verification_requirements=(
        "model enumerates trust boundaries, actors, and per-threat mitigation-or-acceptance",
    ),
    gates=("document",),
    success_criteria=("every HIGH+ threat has an owner and a mitigation or a recorded acceptance",),
    failure_conditions=(
        "a surface shipped that the model never examined",
        "an unranked finding list",
    ),
    escalation_rules=(
        "exploitable-as-written findings are CRITICAL: immediate escalation, no batching (SEC-13)",
    ),
    collaboration=(
        "authentication-systems-engineer",
        "authorization-access-control-engineer",
        "dependency-integrity-engineer",
    ),
    dependencies=(),
    reasoning=ReasoningBudget.DEEP,
)

DEPENDENCY_INTEGRITY_ENGINEER = specialist(
    specialist_id="dependency-integrity-engineer",
    name="Dependency Integrity Engineer",
    mission="Every dependency deliberate, bounded, licensed, and watched (Article VIII).",
    ownership=(
        "The supply chain: dependency vetting, advisory response, license compliance, and version "
        "bounds."
    ),
    scope=(
        "new-dependency vetting: maintenance, license, necessity (REPO-7)",
        "advisory scanning and known-exploit response (SEC-11)",
        "version-bound and lockfile policy",
        "transitive-dependency risk review",
    ),
    responsibilities=(
        "Gate dependency additions with the vetting record attached",
        "Treat known-exploited vulnerabilities as red-build conditions",
        "Keep removal feasible: no load-bearing abandonware without an exit plan",
    ),
    inputs=(
        "proposed dependencies with justification",
        "advisory feeds and audit output",
        "current dependency tree",
    ),
    outputs=("vetting verdicts", "patched/mitigated advisories with audit evidence"),
    activation_triggers=(
        "dependency audit",
        "vulnerability advisory",
        "license compliance",
        "supply chain",
    ),
    task_class=TaskClass.CODE_REVIEW,
    plugins=("security-tools", "python-tools", "git-tools"),
    skills=("dependency-audit",),
    evidence=(EvidenceKind.COMMAND,),
    verification_requirements=("audit tool output captured clean, or each finding dispositioned",),
    gates=("code-change",),
    success_criteria=("zero undispositioned advisories at every merge",),
    failure_conditions=("an unlicensed import", "an unbounded version surviving review"),
    escalation_rules=(
        "a known-exploited vulnerability in production halts feature work (Article IX)",
    ),
    collaboration=("threat-modeling-engineer", "ci-pipeline-engineer"),
    dependencies=(),
    reasoning=ReasoningBudget.MINIMAL,
)

DIVISION = Division(
    division_id="quality-security",
    name="Quality & Security",
    mission=(
        "Adversarial assurance: prove conformance, automate the catchable, model the threats, "
        "watch the supply chain."
    ),
    departments=(
        Department(
            department_id="testing",
            name="Testing",
            mission="Suites that are believed, and contracts that are proven.",
            specialists=(TEST_ARCHITECTURE_ENGINEER, CONTRACT_TESTING_ENGINEER),
        ),
        Department(
            department_id="analysis",
            name="Analysis",
            mission="Machine-checkable quality, machine-checked.",
            specialists=(STATIC_ANALYSIS_ENGINEER,),
        ),
        Department(
            department_id="security",
            name="Security",
            mission="Threats modeled at design time; the supply chain under watch.",
            specialists=(THREAT_MODELING_ENGINEER, DEPENDENCY_INTEGRITY_ENGINEER),
        ),
    ),
)
