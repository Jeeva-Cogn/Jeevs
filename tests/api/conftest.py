"""Control-plane test harness: a real platform with fake capability bundles.

The platform is composed exactly as production composes it — durable SQLite
persistence, the real governed binding of all 35 specialists, real
governance/verification/intelligence — but with the test capability bundles
(:class:`FakeCapability`) and :class:`FakeCognition` injected through the
platform's bundle/cognition seams. This exercises the whole control plane
end to end and green, without a live model or external services.

``client`` is a FastAPI ``TestClient`` whose lifespan starts and stops the
platform; ``admin_token`` bootstraps the first admin key.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from jeevs.agents import CAPABILITY_INTERFACES
from jeevs.api import create_app
from jeevs.organization import PLANNED_PLUGINS
from jeevs.platform import JeevsPlatform
from tests.agents.conftest import FakeCapability, FakeCognition
from tests.conftest import make_config


def fake_bundles(log: list[tuple[str, str]]) -> dict[str, object]:
    """One FakeCapability per planned plugin — answers every interface

    method with a recorded, successful ToolRun."""
    return {
        plugin_id: FakeCapability(plugin_id, log, set())
        for plugin_id in PLANNED_PLUGINS
        if plugin_id in CAPABILITY_INTERFACES
    }


@pytest.fixture
def platform(tmp_path) -> JeevsPlatform:
    log: list[tuple[str, str]] = []
    return JeevsPlatform(
        config=make_config(),
        state_dir=tmp_path / "state",
        backend="sqlite",
        cognition=FakeCognition(),
        bundles=fake_bundles(log),
    )


@pytest.fixture
def client(platform: JeevsPlatform):
    app = create_app(platform)
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def admin_token(client: TestClient) -> str:
    """Bootstrap the first admin key (open while unconfigured)."""
    response = client.post("/api/v1/admin/keys",
                           json={"name": "root", "scopes": ["admin"]})
    assert response.status_code == 201, response.text
    return response.json()["token"]


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
