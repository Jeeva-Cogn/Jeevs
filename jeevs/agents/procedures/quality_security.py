"""Quality & Security division — specialist procedures."""

from __future__ import annotations

from jeevs.agents.base import Procedure, WorkContext
from jeevs.agents.procedures.common import (
    ProcedureFailure,
    claim_artifact,
    claim_run,
    deliver,
    evidence_for,
    input_or_fail,
)


class TestArchitectureEngineer(Procedure):
    specialist_id = "test-architecture-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the code under test and its risk profile")
        await deliver(
            work, artifact="suite_structure.py",
            purpose="design-test-suite",
            inputs={"deliverable": "tiered suite with builders, determinism "
                                   "by injection, and the E2E journey set"},
        )
        python = work.capability("python-tools")
        claim_run(work, "the suite is green", await python.run_tests("."))
        claim_run(
            work, "the suite is green twice consecutively (determinism)",
            await python.run_tests("."),
        )


class ContractTestingEngineer(Procedure):
    specialist_id = "contract-testing-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the published contract that is the promise")
        await deliver(
            work, artifact="conformance_suite.py",
            purpose="build-conformance-suite",
            inputs={"deliverable": "spec-to-implementation cases per declared "
                                   "route/status + the undocumented-surface diff"},
        )
        python = work.capability("python-tools")
        claim_run(work, "the conformance suite passes", await python.run_tests("."))
        fastapi = work.capability("fastapi-tools")
        claim_run(
            work, "the error envelope conforms across failure routes",
            await fastapi.probe("GET", "/api/v1/__conformance__/error-shape", 404),
        )


class StaticAnalysisEngineer(Procedure):
    specialist_id = "static-analysis-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the tree and the analysis posture to enforce")
        work.method(("Checklist", "Validation"))  # consult the policy rulebook
        python = work.capability("python-tools")
        lint = await python.lint(".")
        types = await python.typecheck(".")
        if not (lint.ok and types.ok):
            # One cognition call (MINIMAL tier): the tightening/config change
            # that makes the findings pass or explicitly ratchets them.
            await deliver(
                work, artifact="analysis_policy.toml",
                purpose="tighten-analysis-policy",
                inputs={"lint_findings": lint.output or lint.summary,
                        "type_findings": types.output or types.summary,
                        "deliverable": "committed config: fixes or "
                                       "shrink-only ratchet entries with issues"},
            )
            lint = await python.lint(".")
            types = await python.typecheck(".")
        claim_run(work, "lint clean on the touched tree", lint)
        claim_run(work, "types clean on the touched tree", types)


class ThreatModelingEngineer(Procedure):
    specialist_id = "threat-modeling-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the design under review and its deployment topology")
        security = work.capability("security-tools")
        secrets = await security.scan_secrets(".")
        model = await deliver(
            work, artifact="threat-model.md",
            purpose="model-threats",
            inputs={"secret_scan": secrets.summary,
                    "deliverable": "boundary diagram, STRIDE per boundary "
                                   "(AI paths included), ranked register with owners"},
        )
        if "CRITICAL" in model.upper() and "mitigation" not in model.lower():
            raise ProcedureFailure(
                "CRITICAL threat without a mitigation or acceptance — "
                "escalation required, not a report"
            )
        claim_artifact(
            work, "every enumerated threat carries mitigation-or-acceptance with an owner",
            "threat-model.md", "ranked threat register",
        )
        work.claim(
            "the secret scan informed the model", evidence_for(work, secrets)
        )


class DependencyIntegrityEngineer(Procedure):
    specialist_id = "dependency-integrity-engineer"

    async def run(self, work: WorkContext) -> None:
        input_or_fail(work, "the dependency change or the tree to audit")
        work.method(("Checklist", "Validation"))  # consult the audit protocol
        security = work.capability("security-tools")
        audit = await security.audit_dependencies(".")
        audit_record = evidence_for(work, audit)
        if audit.ok:
            work.claim("the dependency audit is clean", audit_record)
        else:
            # One cognition call (MINIMAL): dispositions for every finding.
            # The claim is backed by the audit run itself (COMMAND evidence);
            # the dispositions ride as the result artifact.
            await deliver(
                work, artifact="dispositions.md",
                purpose="disposition-advisories",
                inputs={"findings": audit.output or audit.summary,
                        "deliverable": "per-finding disposition: patched / "
                                       "mitigated(control) / not-exploitable(reason)"},
            )
            work.claim(
                "every advisory finding is dispositioned in dispositions.md",
                audit_record,
            )
        claim_run(work, "no secrets in the tree",
                  await security.scan_secrets("."))


PROCEDURES: tuple[type[Procedure], ...] = (
    TestArchitectureEngineer,
    ContractTestingEngineer,
    StaticAnalysisEngineer,
    ThreatModelingEngineer,
    DependencyIntegrityEngineer,
)
