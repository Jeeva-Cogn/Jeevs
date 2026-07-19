"""Command Center: real state in, disconnected panels disclosed."""

from pathlib import Path

from jeevs.delivery import BackgroundDeliveryService
from jeevs.intelligence import DeliveryLearning
from jeevs.knowledge import SourceRef
from jeevs.observability import CommandCenter, render_command_center
from jeevs.persistence import InMemoryKeyValueStore
from jeevs.tools import ToolRegistry
from tests.delivery.test_director import todo_request
from tests.delivery.test_portfolio_background import make_portfolio
from tests.tools.test_framework import make_tool


async def test_snapshot_reflects_live_components(tmp_path: Path) -> None:
    portfolio, _ = await make_portfolio(tmp_path)
    report = await portfolio.deliver("todo-app", todo_request())
    assert report.completed

    background = BackgroundDeliveryService(portfolio, InMemoryKeyValueStore())
    await background.submit("crm", todo_request())  # queued, not yet run

    knowledge = portfolio.knowledge
    await knowledge.ingest("adr.md", "ADR", "we chose kafka",
                           SourceRef("markdown", "adr.md"))

    tools = ToolRegistry()
    adapter, _ = make_tool()
    tools.register(adapter)
    await adapter.invoke("ping")

    learning = DeliveryLearning()
    learning.ingest(report)

    # The delivered project's director holds the real Prime instance.
    prime = portfolio.director_for("todo-app")._prime
    center = CommandCenter(
        prime=prime, portfolio=portfolio, background=background,
        knowledge=knowledge, tools=tools, learning=learning,
    )
    snapshot = await center.snapshot()
    data = snapshot.as_dict()

    assert data["prime"]["health"] == "healthy"
    assert data["prime"]["directives_total"] >= 1
    assert data["prime"]["tokens_spent"] > 0
    assert data["projects"][1]["project_id"] == "todo-app"
    assert data["projects"][1]["deliveries"] == 1
    assert data["background"]["queue"]["queued"] == 1
    assert data["knowledge"]["stats"]["documents"] > 0
    assert data["tools"]["health"][0]["tool"] == "pinger"
    assert data["tools"]["health"][0]["calls"] == 1
    assert data["learning"]["deliveries"] == 1

    rendered = render_command_center(snapshot)
    assert "# Prime Command Center" in rendered
    assert "todo-app: 1 delivery(ies)" in rendered
    assert "pinger: configured" in rendered
    assert "deliveries observed: 1" in rendered


async def test_disconnected_panels_are_disclosed() -> None:
    center = CommandCenter()
    snapshot = await center.snapshot()
    data = snapshot.as_dict()
    assert data["prime"] is None
    assert data["projects"] is None
    assert data["background"] is None
    rendered = render_command_center(snapshot)
    # "not connected" is rendered, never a fake zero.
    assert rendered.count("not connected") == 6
