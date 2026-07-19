"""Requirements engine: deterministic floor, model-backed path, honesty."""

import json

import pytest

from jeevs.agents import CognitionRequest, CognitionResponse
from jeevs.delivery import (
    CognitiveRequirementsAnalyst,
    ProductRequest,
    ProductRequirements,
    RequirementsError,
    StructuredRequirementsAnalyst,
)


class ScriptedCognition:
    """CognitionProvider stub returning a fixed body."""

    def __init__(self, content: str) -> None:
        self.content = content
        self.requests: list[CognitionRequest] = []

    async def generate(self, request: CognitionRequest) -> CognitionResponse:
        self.requests.append(request)
        return CognitionResponse(
            content=self.content, input_tokens=100, output_tokens=200
        )


PRD_JSON = {
    "summary": "A modern todo application.",
    "product_requirements": [
        {"req_id": "R1", "statement": "users can create todo items"},
        {"req_id": "R2", "statement": "users can complete todo items"},
    ],
    "acceptance_criteria": ["items can be created and completed"],
    "technical_requirements": [
        {"req_id": "T1", "statement": "state is persisted in a database"},
    ],
    "constraints": ["no external services"],
    "assumptions": ["single-user scope inferred from the request"],
    "risks": [
        {"risk_id": "K1", "description": "scope creep", "severity": "low",
         "mitigation": "acceptance criteria are the boundary"},
    ],
}


async def test_structured_analyst_asks_when_nothing_is_declared() -> None:
    outcome = await StructuredRequirementsAnalyst().analyze(
        ProductRequest(statement="build a modern todo application")
    )
    assert not outcome.clear
    assert outcome.prd is None
    assert len(outcome.clarifications) == 2  # requirements + acceptance criteria


async def test_structured_analyst_builds_prd_from_declared_structure() -> None:
    outcome = await StructuredRequirementsAnalyst().analyze(ProductRequest(
        statement="build a todo app",
        project_name="todo-app",
        declared_requirements=("create items", "complete items"),
        declared_acceptance_criteria=("items round-trip",),
        declared_technical_requirements=("persist to disk",),
        constraints=("python only",),
    ))
    assert outcome.clear
    prd = outcome.prd
    assert prd is not None
    assert prd.requirement_ids() == ("R1", "R2", "T1")
    assert prd.constraints == ("python only",)
    # Deterministic floor: nothing is invented.
    assert prd.assumptions == ()
    assert prd.risks == ()


async def test_cognitive_analyst_parses_model_prd() -> None:
    provider = ScriptedCognition(json.dumps(PRD_JSON))
    outcome = await CognitiveRequirementsAnalyst(provider).analyze(
        ProductRequest(statement="build a modern todo application",
                       project_name="todo-app",
                       constraints=("offline-capable",))
    )
    assert outcome.clear
    prd = outcome.prd
    assert prd is not None
    assert prd.project_name == "todo-app"
    assert prd.requirement_ids() == ("R1", "R2", "T1")
    # Operator constraints always survive, ahead of model-added ones.
    assert prd.constraints[0] == "offline-capable"
    assert "no external services" in prd.constraints
    assert prd.risks[0].risk_id == "K1"


async def test_cognitive_analyst_surfaces_clarifications() -> None:
    provider = ScriptedCognition(
        json.dumps({"clarifications": ["single-user or multi-user?"]})
    )
    outcome = await CognitiveRequirementsAnalyst(provider).analyze(
        ProductRequest(statement="build something")
    )
    assert not outcome.clear
    assert outcome.clarifications == ("single-user or multi-user?",)


async def test_cognitive_analyst_rejects_malformed_output() -> None:
    provider = ScriptedCognition("I think you should build it with love")
    with pytest.raises(RequirementsError):
        await CognitiveRequirementsAnalyst(provider).analyze(
            ProductRequest(statement="build a todo app")
        )


async def test_cognitive_analyst_rejects_schema_violations() -> None:
    provider = ScriptedCognition(json.dumps({
        "summary": "x", "product_requirements": [], "acceptance_criteria": [],
    }))
    with pytest.raises(RequirementsError):
        await CognitiveRequirementsAnalyst(provider).analyze(
            ProductRequest(statement="build a todo app")
        )


def test_prd_json_round_trip() -> None:
    prd = ProductRequirements.from_dict({
        **PRD_JSON, "project_name": "todo-app",
        "request_statement": "build a todo app",
    })
    assert ProductRequirements.from_dict(prd.as_dict()) == prd


def test_request_slug() -> None:
    assert ProductRequest(statement="Build a Modern Todo App!").slug() == \
        "build-a-modern-todo-app"
    assert ProductRequest(statement="x", project_name="My CRM").slug() == "my-crm"
