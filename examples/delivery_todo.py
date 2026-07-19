""""Prime, build a modern Todo application" — end to end.

The full autonomous delivery lifecycle over the real runtime: requirements
→ architecture (reviewed by Prime) → planning over the organization's
specialists → implementation through Prime's directive pipeline →
self-review of the produced workspace → deliverables → sign-off.

Runs keyless: specialist executors are scripted stubs at the same seam
where model-backed specialists plug in (``bind_governed_organization`` +
a real provider swaps them for the production organization). Everything
else — governance, budgets, verification, gates, the workspace, reviews,
checkpoints — is the real thing, and the reviews really execute against
the files on disk.

    python -m examples.delivery_todo
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from jeevs.config import JeevsConfig
from jeevs.delivery import (
    ConventionArchitect,
    DeliveryDirector,
    DeliveryPlanner,
    DocumentationPresenceRunner,
    ProductRequest,
    ProgressReporter,
    PythonSyntaxLintRunner,
    ReviewBoard,
    StaticSecurityScanRunner,
    StructuredRequirementsAnalyst,
)
from jeevs.organization import load_organization
from jeevs.prime import Prime, PrimeServices
from jeevs.quality import Finding, QualityGate, Severity
from jeevs.routing import TaskClass
from jeevs.verification import (
    CheckOutcome,
    Claim,
    Evidence,
    EvidenceKind,
    VerificationResult,
)

CRITERIA = (
    "todo items can be created, listed, and completed",
    "completed items are excluded from the active list",
)

# What each scripted specialist "produces". A model-backed organization
# generates these for real; the shapes and the pipeline are identical.
SCRIPTS: dict[str, dict[str, str]] = {
    "module-domain": {"todo_app/domain.py": (
        '"""Todo domain: items, completion, active filtering."""\n\n'
        "def add_item(items: list, title: str) -> dict:\n"
        '    item = {"title": title, "done": False}\n'
        "    items.append(item)\n"
        "    return item\n\n"
        "def complete(item: dict) -> None:\n"
        '    item["done"] = True\n\n'
        "def active(items: list) -> list:\n"
        '    return [i for i in items if not i["done"]]\n'
    )},
    "module-storage": {"todo_app/storage.py": (
        '"""In-memory store for todo items."""\n\nSTORE: list = []\n'
    )},
    "module-api": {"todo_app/api.py": (
        '"""API layer: route table over the domain operations."""\n\n'
        'ROUTES = ["/health", "/items"]\n'
    )},
    "module-web": {"todo_app/web/index.html": (
        "<!doctype html><title>todo</title><h1>Todo</h1>"
    )},
    "assurance-tests": {"tests/test_todo.py": (
        "from todo_app.domain import active, add_item, complete\n\n"
        "def test_lifecycle():\n"
        "    items = []\n"
        "    item = add_item(items, 'write example')\n"
        "    complete(item)\n"
        "    assert active(items) == []\n"
    )},
    "assurance-docs": {"README.md": (
        "# todo-app\n\nA small todo application delivered by Prime's "
        "autonomous pipeline. Items can be created, listed, and completed; "
        "completed items leave the active list. See ARCHITECTURE.md for the "
        "design, DEPLOYMENT.md for rollout, and TEST_REPORT.md for the "
        "review evidence.\n"
    )},
    "assurance-security": {"threat-model.md": "# Threat model\n\nNo findings.\n"},
    "assurance-review": {"review-notes.md": "# Final review\n\nApproved.\n"},
}


class ScriptedSpecialists:
    """Stub executor honoring the specialist output contract."""

    async def execute(self, run: Any, step: Any) -> dict[str, Any]:
        step_id = step.spec.step_id
        claims = [f"claim {step_id}"]
        if step_id == "assurance-review":
            claims.extend(CRITERIA)
        return {
            "result": dict(SCRIPTS.get(step_id, {})),
            "claims": claims,
            "usage": {"input_tokens": 200, "output_tokens": 100},
        }


class ObservationVerifier:
    """Verifies claims as observed facts; criteria only against evidence."""

    name = "observation-verifier"

    def __init__(self) -> None:
        self.observed: set[str] = set()

    def can_verify(self, claim: Claim) -> bool:
        return True

    async def verify(self, claim: Claim) -> VerificationResult:
        if claim.step_id == "success-criteria":
            if claim.statement in self.observed:
                return VerificationResult(
                    claim, CheckOutcome.PASSED,
                    (Evidence(EvidenceKind.COMMAND,
                              f"observed: {claim.statement}"),),
                    self.name,
                )
            return VerificationResult(
                claim, CheckOutcome.INCONCLUSIVE, (), self.name, "no evidence yet"
            )
        self.observed.add(claim.statement)
        return VerificationResult(
            claim, CheckOutcome.PASSED,
            (Evidence(EvidenceKind.COMMAND, f"captured: {claim.statement}"),),
            self.name,
        )


class EvidenceRequired:
    name = "evidence-required"

    def evaluate(self, results: list[VerificationResult]) -> list[Finding]:
        return [
            Finding(self.name, Severity.ERROR, f"unbacked: {r.claim.statement}")
            for r in results if not r.is_backed
        ]


async def main() -> dict[str, Any]:
    config = JeevsConfig.model_validate({
        "tokens": {"session_budget": 8_000_000, "task_budget": 1_500_000},
        "prime": {"auto_approve_token_ceiling": 1_000_000},
    })
    services = PrimeServices.standard(config)
    services.verifiers.register(ObservationVerifier())
    services.gates.register(QualityGate("code-change", [EvidenceRequired()]))
    services.gates.register(QualityGate("document", [EvidenceRequired()]))
    prime = Prime(services)
    prime.specialists.register(
        "scripted-specialists",
        (TaskClass.CODE_GENERATION, TaskClass.DEEP_REASONING, TaskClass.CODE_REVIEW),
        ScriptedSpecialists,
    )
    await prime.start()

    workspace_root = Path(tempfile.mkdtemp(prefix="jeevs-delivery-"))
    director = DeliveryDirector(
        prime=prime,
        services=services,
        planner=DeliveryPlanner(load_organization()),
        analyst=StructuredRequirementsAnalyst(),
        architect=ConventionArchitect(),
        board=ReviewBoard((
            PythonSyntaxLintRunner(),
            StaticSecurityScanRunner(),
            DocumentationPresenceRunner(),
        )),
        workspace_root=workspace_root,
        progress=ProgressReporter(print),
    )

    report = await director.deliver(ProductRequest(
        statement="build a modern Todo application",
        project_name="todo-app",
        declared_requirements=(
            "users can create todo items",
            "users can list and complete todo items",
        ),
        declared_acceptance_criteria=CRITERIA,
        declared_technical_requirements=("persist items in a database",),
        constraints=("python only",),
    ))

    print()
    print(f"outcome: {report.outcome}")
    print(f"workspace: {report.workspace_root}")
    if report.sign_off is not None:
        print(f"sign-off ({'granted' if report.sign_off.signed else 'withheld'}):")
        for check in report.sign_off.checks:
            print(f"  - {check}")
    if report.deliverables is not None:
        print("deliverables:")
        for path in report.deliverables.paths():
            print(f"  - {path.relative_to(report.workspace_root)}")
    return {"outcome": report.outcome, "workspace": str(report.workspace_root)}


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
