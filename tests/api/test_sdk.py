"""The SDK in both modes: local (in-process) and remote (over the app)."""

import httpx
import pytest

from jeevs.api import create_app
from jeevs.platform import JeevsPlatform
from jeevs.sdk import JeevsClient, JeevsError
from tests.agents.conftest import FakeCognition
from tests.api.conftest import fake_bundles
from tests.conftest import make_config


def make_platform(tmp_path) -> JeevsPlatform:
    log: list[tuple[str, str]] = []
    return JeevsPlatform(
        config=make_config(), state_dir=tmp_path / "state", backend="sqlite",
        cognition=FakeCognition(), bundles=fake_bundles(log),
    )


_INVOICES = dict(
    statement="design and implement the invoices API",
    success_criteria=("route conforms: GET /api/v1/resource -> 200",),
    work_items=(
        {"specialist_id": "api-contract-architect", "item_id": "contract",
         "description": "design the invoices api contract"},
        {"specialist_id": "fastapi-runtime-specialist", "item_id": "implement",
         "description": "implement the invoices routes", "depends_on": ("contract",)},
    ),
)


async def test_local_mode_executes_and_reports(tmp_path) -> None:
    platform = make_platform(tmp_path)
    await platform.start()
    try:
        client = JeevsClient.local(platform)
        assert client.is_local
        report = await client.execute(**_INVOICES, poll_interval=0.02)
        assert report["outcome"] == "completed"
        assert len(report["steps"]) == 2

        analytics = await client.analytics()
        assert dict(analytics["token_consumers"])["api-contract-architect"] > 0
        dashboard = await client.dashboard()
        assert "Engineering Intelligence Dashboard" in dashboard
    finally:
        await platform.stop()


async def test_local_mode_streams_buffered_events(tmp_path) -> None:
    platform = make_platform(tmp_path)
    await platform.start()
    try:
        client = JeevsClient.local(platform)
        await client.execute(**_INVOICES, poll_interval=0.02)
        events = [e async for e in client.stream_events()]
        assert events
        assert any("directive" in e["name"] for e in events)
    finally:
        await platform.stop()


async def test_remote_mode_against_the_app(tmp_path) -> None:
    platform = make_platform(tmp_path)
    app = create_app(platform)
    transport = httpx.ASGITransport(app=app)
    base = "http://control-plane"
    # Drive the app's lifespan so the platform starts/stops.
    async with (
        httpx.AsyncClient(transport=transport, base_url=base) as http,
        app.router.lifespan_context(app),
    ):
        # Bootstrap an admin key through the running app.
        issued = await http.post("/api/v1/admin/keys",
                                 json={"name": "root", "scopes": ["admin"]})
        token = issued.json()["token"]

        client = JeevsClient(base_url=base, api_key=token, http=http)
        report = await client.execute(**_INVOICES, poll_interval=0.02)
        assert report["outcome"] == "completed"

        projects = await client.create_project("Invoice API")
        assert projects["project_id"] == "invoice-api"


async def test_remote_mode_surfaces_http_errors(tmp_path) -> None:
    platform = make_platform(tmp_path)
    app = create_app(platform)
    transport = httpx.ASGITransport(app=app)
    async with (
        httpx.AsyncClient(transport=transport, base_url="http://cp") as http,
        app.router.lifespan_context(app),
    ):
        issued = await http.post("/api/v1/admin/keys",
                                 json={"name": "root", "scopes": ["read"]})
        token = issued.json()["token"]
        client = JeevsClient(base_url="http://cp", api_key=token, http=http)
        # A read-only key cannot execute — the SDK raises JeevsError(403).
        with pytest.raises(JeevsError) as excinfo:
            await client.execute(statement="do work", wait=False)
        assert excinfo.value.status_code == 403
