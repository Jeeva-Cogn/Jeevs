"""Live narration and deliverable assembly honesty."""

from pathlib import Path

from jeevs.delivery import (
    ConventionArchitect,
    DeliveryPhase,
    ProgressReporter,
    ProjectWorkspace,
    ReportDigest,
    ReviewKind,
    ReviewReport,
    ReviewResult,
    assemble_deliverables,
    step_labels_for_lanes,
)
from jeevs.events import CoreEvents, Event, EventBus, EventCategory
from tests.delivery.test_architecture import prd


async def test_progress_narrates_phases_and_bus_steps() -> None:
    seen: list[str] = []
    reporter = ProgressReporter(listener=seen.append)
    reporter.phase(DeliveryPhase.REQUIREMENTS)
    reporter.phase(DeliveryPhase.ARCHITECTURE)

    bus = EventBus()
    reporter.register_steps(step_labels_for_lanes({
        "module-api": "backend", "module-web": "frontend",
        "assurance-tests": "tests",
    }))
    reporter.attach(bus)
    for step_id in ("module-api", "module-api", "module-web", "assurance-tests"):
        await bus.publish(Event(
            CoreEvents.STEP_STARTED, EventCategory.WORKFLOW,
            {"step_id": step_id}, source="prime",
        ))
    reporter.detach()
    reporter.phase(DeliveryPhase.COMPLETED)

    assert seen == [
        "Planning...", "Architecture...",
        "Backend...", "Frontend...", "Testing...",  # repeats de-duplicated
        "Completed.",
    ]


async def test_deliverables_are_assembled_from_recorded_state(
    tmp_path: Path,
) -> None:
    workspace = ProjectWorkspace(tmp_path, "todo-app")
    workspace.write_source("todo_app/domain.py", "x = 1\n")
    design = (await ConventionArchitect().design(prd())).design
    assert design is not None
    review = ReviewReport(
        results=(
            ReviewResult(ReviewKind.LINT, True, "4 file(s) compiled cleanly",
                         evidence="compile() over 4 file(s) under src/"),
            ReviewResult(ReviewKind.SECURITY, False, "1 security finding(s)",
                         details="domain.py:7: hardcoded secret assignment",
                         evidence="pattern scan"),
        ),
        missing=(ReviewKind.PERFORMANCE,),
    )
    digest = ReportDigest(
        outcome="completed", statement="Deliver todo-app",
        summary="objective achieved", actual_tokens=2400,
        models=("claude-sonnet-5",),
    )
    bundle = assemble_deliverables(
        workspace, prd(), design, (digest,), review, version="0.1.0"
    )
    for path in bundle.paths():
        assert path.exists(), path

    test_report = bundle.test_report.read_text()
    assert "| security | FAILED | yes" in test_report
    assert "| performance | **not reviewed** | no runner registered" in test_report
    assert "hardcoded secret assignment" in test_report

    notes = bundle.release_notes.read_text()
    assert "[completed] Deliver todo-app" in notes
    assert "2400 tokens" in notes
    assert "security: FAILED" in notes

    api = bundle.api.read_text()
    assert "| `GET` | `/items` |" in api
    deployment = bundle.deployment.read_text()
    assert deployment.splitlines()[2].startswith("1. ")


async def test_test_report_without_reviews_is_explicit(tmp_path: Path) -> None:
    workspace = ProjectWorkspace(tmp_path, "todo-app")
    design = (await ConventionArchitect().design(prd())).design
    assert design is not None
    bundle = assemble_deliverables(workspace, prd(), design, (), None)
    assert "No reviews were executed" in bundle.test_report.read_text()


async def test_specialist_readme_is_kept(tmp_path: Path) -> None:
    workspace = ProjectWorkspace(tmp_path, "todo-app")
    workspace.write_source("README.md", "# the specialist's README\n")
    design = (await ConventionArchitect().design(prd())).design
    assert design is not None
    bundle = assemble_deliverables(workspace, prd(), design, (), None)
    assert bundle.readme == workspace.src / "README.md"
    assert not (workspace.root / "README.md").exists()


def test_report_digest_round_trip() -> None:
    digest = ReportDigest(outcome="failed", statement="s", summary="sum",
                          actual_tokens=None, models=())
    assert ReportDigest.from_dict(digest.as_dict()) == digest
