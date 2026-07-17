"""Intelligence endpoints and live event streaming."""

import json
import time

from fastapi.testclient import TestClient

from tests.api.conftest import auth


def _run_one_directive(client: TestClient, token: str) -> None:
    body = {
        "statement": "design and implement the invoices API",
        "success_criteria": ["route conforms: GET /api/v1/resource -> 200"],
        "project": "invoice-api",
        "work_items": [
            {"specialist_id": "api-contract-architect", "item_id": "contract",
             "description": "design the invoices api contract"},
            {"specialist_id": "fastapi-runtime-specialist", "item_id": "implement",
             "description": "implement the invoices routes per the contract",
             "depends_on": ["contract"]},
        ],
    }
    submission_id = client.post("/api/v1/directives", json=body,
                               headers=auth(token)).json()["submission_id"]
    for _ in range(50):
        state = client.get(f"/api/v1/directives/{submission_id}",
                          headers=auth(token)).json()["state"]
        if state in ("concluded", "failed"):
            return
        time.sleep(0.05)
    raise AssertionError("directive did not conclude")


def test_dashboard_and_analytics(client: TestClient, admin_token: str) -> None:
    _run_one_directive(client, admin_token)

    dashboard = client.get("/api/v1/intelligence/dashboard",
                          headers=auth(admin_token))
    assert dashboard.status_code == 200
    assert "Engineering Intelligence Dashboard" in dashboard.text

    analytics = client.get("/api/v1/intelligence/analytics",
                          headers=auth(admin_token)).json()
    consumers = dict(analytics["token_consumers"])
    assert "api-contract-architect" in consumers
    assert analytics["clarification_rate"] == 0.0
    assert analytics["collaboration_pairs"][0]["count"] >= 1


def test_sse_body_serializes_buffered_events(client: TestClient,
                                             admin_token: str) -> None:
    """The SSE route body replays buffered events as well-formed frames.

    Driving the generator directly (with a request that reports itself
    disconnected after catch-up) tests the real serialization without a
    TestClient long-lived-stream read, which blocks on an endless stream."""
    import asyncio

    from jeevs.api.streaming import _sse_body

    _run_one_directive(client, admin_token)
    platform = client.app.state.platform

    class DisconnectedAfterCatchup:
        async def is_disconnected(self) -> bool:
            return True

    async def collect() -> list[str]:
        frames = []
        async for frame in _sse_body(DisconnectedAfterCatchup(), platform, 0):
            frames.append(frame)
        return frames

    frames = asyncio.run(collect())
    data_events = [json.loads(f.split("data: ", 1)[1].split("\n\n")[0])
                   for f in frames if f.startswith("id: ")]
    assert data_events, "expected buffered events to be replayed"
    assert all("sequence" in e and "name" in e for e in data_events)
    assert any("directive" in e["name"] for e in data_events)


def test_stream_requires_valid_token(client: TestClient) -> None:
    with client.stream("GET", "/api/v1/events/stream?token=jvs_bad_key") as resp:
        assert resp.status_code == 401


def test_websocket_stream(client: TestClient, admin_token: str) -> None:
    _run_one_directive(client, admin_token)
    with client.websocket_connect(
        f"/api/v1/events/ws?token={admin_token}"
    ) as ws:
        first = ws.receive_json()
        assert "sequence" in first and "name" in first
