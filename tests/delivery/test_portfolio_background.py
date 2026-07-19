"""Multi-project portfolio isolation and autonomous background execution."""

from pathlib import Path

import pytest

from jeevs.collaboration import RecordingNotificationSink
from jeevs.delivery import (
    BackgroundDeliveryService,
    BackgroundJobError,
    DeliveryDirector,
    DeliveryOutcome,
    PortfolioError,
    ProjectPortfolio,
    ProjectRecord,
)
from jeevs.persistence import InMemoryKeyValueStore
from tests.delivery.conftest import (
    DeliveryStubExecutor,
    delivery_scripts,
    make_director,
    make_prime,
)
from tests.delivery.test_director import todo_request


async def make_portfolio(tmp_path: Path) -> tuple[ProjectPortfolio, dict]:
    """A portfolio with a fresh Prime stack per project — full isolation,
    exactly the production shape (directors are built ahead, async)."""
    executors: dict[str, DeliveryStubExecutor] = {}
    directors: dict[str, DeliveryDirector] = {}

    def factory(record: ProjectRecord) -> DeliveryDirector:
        return directors[record.project_id]

    portfolio = ProjectPortfolio(tmp_path, factory)
    for project_id in ("todo-app", "crm"):
        record = portfolio.register(project_id)
        executor = DeliveryStubExecutor(delivery_scripts())
        executors[project_id] = executor
        prime, services = await make_prime(executor)
        directors[project_id] = make_director(
            prime, services, record.workspace_root
        )
    return portfolio, executors


async def test_projects_are_isolated_but_share_knowledge(
    tmp_path: Path,
) -> None:
    portfolio, executors = await make_portfolio(tmp_path)

    report = await portfolio.deliver("todo-app", todo_request())
    assert report.outcome == DeliveryOutcome.COMPLETED, report.failure_reason
    # Only todo-app's stack ran; crm's specialists were never touched.
    assert executors["todo-app"].calls
    assert not executors["crm"].calls
    # Workspaces live under separate project roots.
    assert report.workspace_root.is_relative_to(tmp_path / "todo-app")

    # The delivery fed the project's knowledge scope automatically.
    answer = await portfolio.ask("todo-app", "layered architecture domain")
    assert answer.found
    # The sibling project sees none of it.
    crm_answer = await portfolio.ask("crm", "layered architecture domain")
    assert not crm_answer.found

    # Deliberate sharing makes one document visible portfolio-wide.
    await portfolio.share_knowledge(
        "todo-app", "error-envelope.md", "Error envelope standard",
        "All services use the uniform error envelope with code and message.",
    )
    shared = await portfolio.ask("crm", "uniform error envelope")
    assert shared.found

    history = portfolio.history("todo-app")
    assert len(history) == 1 and history[0].outcome == "completed"
    assert history[0].quality_confidence is not None

    status = portfolio.status("todo-app")
    assert status["deliveries"] == 1
    assert status["workspaces"][0]["checkpoints"] == 6
    assert portfolio.history("crm") == ()

    with pytest.raises(PortfolioError):
        portfolio.get("unknown")
    with pytest.raises(PortfolioError):
        portfolio.register("crm")


async def test_background_jobs_run_retry_and_notify(tmp_path: Path) -> None:
    portfolio, executors = await make_portfolio(tmp_path)
    sink = RecordingNotificationSink()
    service = BackgroundDeliveryService(
        portfolio, InMemoryKeyValueStore(),
        notifications=sink, max_attempts=2,
    )

    task_id = await service.submit("todo-app", todo_request())
    outcomes = await service.run_pending()
    assert len(outcomes) == 1
    assert outcomes[0].outcome == DeliveryOutcome.COMPLETED
    assert outcomes[0].task_id == task_id

    # The notification came through the real sink.
    assert sink.sent
    note = sink.sent[-1]
    assert note.recipient == "operator" and "todo-app" in note.subject

    # Everything is on the project timeline — no hidden execution.
    workspace_root = portfolio.get("todo-app").workspace_root / "todo-app"
    timeline = (workspace_root / "timeline.jsonl").read_text()
    assert "background.job.queued" in timeline
    assert "background.job.started" in timeline
    assert "background.job.finished" in timeline

    with pytest.raises(BackgroundJobError):
        await service.submit("todo-app", todo_request(), mode="explode")


async def test_background_crash_retries_then_fails_honestly(
    tmp_path: Path,
) -> None:
    portfolio, _ = await make_portfolio(tmp_path)

    class ExplodingPortfolio(ProjectPortfolio):
        async def deliver(self, project_id, request):  # type: ignore[override]
            raise RuntimeError("infrastructure exploded")

    exploding = ExplodingPortfolio(
        portfolio.root, portfolio.director_for, knowledge=portfolio.knowledge
    )
    exploding._projects = portfolio._projects
    exploding._history = portfolio._history

    sink = RecordingNotificationSink()
    service = BackgroundDeliveryService(
        exploding, InMemoryKeyValueStore(), notifications=sink, max_attempts=2,
    )
    await service.submit("todo-app", todo_request())

    first = await service.run_pending(limit=1)
    assert "retrying" in first[0].outcome

    second = await service.run_pending(limit=1)
    assert second[0].outcome.startswith("failed:")
    assert "infrastructure exploded" in second[0].outcome
    assert any("crashed" in note.subject for note in sink.sent)


async def test_scheduled_work_reaches_the_queue(tmp_path: Path) -> None:
    portfolio, _ = await make_portfolio(tmp_path)
    service = BackgroundDeliveryService(portfolio, InMemoryKeyValueStore())

    await service.schedule("nightly-todo", "todo-app", todo_request(),
                           interval_seconds=0.0)
    report = await service.tick()
    assert "nightly-todo" in report.submitted

    outcomes = await service.run_pending()
    assert len(outcomes) == 1
    assert outcomes[0].outcome == DeliveryOutcome.COMPLETED

    with pytest.raises(BackgroundJobError):
        await service.schedule("bad", "todo-app", todo_request())
