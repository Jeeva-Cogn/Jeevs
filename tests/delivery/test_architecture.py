"""Architecture mode: convention design, Prime's review, model-backed path."""

import json

import pytest

from jeevs.delivery import (
    ArchitectureDesign,
    ArchitectureError,
    ArchitectureReviewer,
    CognitiveArchitect,
    ConventionArchitect,
    Lane,
    ModuleSpec,
    render_design_markdown,
)
from jeevs.delivery.requirements import ProductRequirements, Requirement
from tests.delivery.test_requirements import ScriptedCognition


def prd() -> ProductRequirements:
    return ProductRequirements(
        project_name="todo-app",
        request_statement="build a todo app",
        summary="A todo application.",
        product_requirements=(
            Requirement("R1", "create items"),
            Requirement("R2", "complete items"),
        ),
        acceptance_criteria=("items round-trip",),
        technical_requirements=(
            Requirement("T1", "persist items in a database", "technical"),
        ),
    )


async def test_convention_architect_passes_prime_review() -> None:
    outcome = await ConventionArchitect().design(prd())
    assert outcome.clear
    design = outcome.design
    assert design is not None
    review = ArchitectureReviewer().review(design, prd())
    assert review.approved, [f.message for f in review.blocking]
    # Every declared requirement is covered by some module.
    covered = {req for m in design.modules for req in m.covers}
    assert covered == {"R1", "R2", "T1"}
    # The derivation is disclosed, not hidden.
    assert any("ConventionArchitect" in note for note in design.notes)


async def test_reviewer_blocks_uncovered_requirements_and_bad_deps() -> None:
    design = ArchitectureDesign(
        project_name="todo-app",
        system_design="something",
        modules=(
            ModuleSpec("api", "the api", Lane.BACKEND,
                       depends_on=("ghost",), covers=("R1", "R9")),
        ),
        folder_structure=("api.py",),
        deployment_plan=("ship it",),
    )
    review = ArchitectureReviewer().review(design, prd())
    assert not review.approved
    messages = " | ".join(f.message for f in review.blocking)
    assert "unknown modules ['ghost']" in messages
    assert "undeclared requirements ['R9']" in messages
    assert "covered by no module" in messages


def test_reviewer_detects_cycles() -> None:
    design = ArchitectureDesign(
        project_name="x", system_design="d",
        modules=(
            ModuleSpec("a", "a", Lane.BACKEND, depends_on=("b",),
                       covers=("R1", "R2", "T1")),
            ModuleSpec("b", "b", Lane.BACKEND, depends_on=("a",)),
        ),
        folder_structure=("a.py",), deployment_plan=("step",),
    )
    review = ArchitectureReviewer().review(design, prd())
    assert any("cycle" in f.message for f in review.blocking)


async def test_design_round_trip_and_diagram() -> None:
    design = (await ConventionArchitect().design(prd())).design
    assert design is not None
    assert ArchitectureDesign.from_dict(design.as_dict()) == design
    diagram = design.module_diagram()
    assert diagram.startswith("graph TD")
    assert "api --> domain" in diagram


async def test_render_design_markdown_traceability() -> None:
    design = (await ConventionArchitect().design(prd())).design
    assert design is not None
    text = render_design_markdown(design, prd())
    assert "```mermaid" in text
    assert "| R1 | create items | domain |" in text
    assert "## Deployment plan" in text


async def test_cognitive_architect_parses_and_rejects() -> None:
    body = {
        "system_design": "one module",
        "modules": [{"name": "app", "purpose": "everything", "lane": "backend",
                     "covers": ["R1", "R2", "T1"]}],
        "folder_structure": ["app.py"],
        "deployment_plan": ["run it"],
    }
    outcome = await CognitiveArchitect(
        ScriptedCognition(json.dumps(body))
    ).design(prd())
    assert outcome.clear
    assert outcome.design is not None
    assert outcome.design.project_name == "todo-app"

    with pytest.raises(ArchitectureError):
        await CognitiveArchitect(
            ScriptedCognition("no json here")
        ).design(prd())
