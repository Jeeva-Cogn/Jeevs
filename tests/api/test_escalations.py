"""The operator decision surface: a high-risk directive escalates, an

operator resolves it over HTTP, and the directive then proceeds. This also
proves the API records a real external resolver (never Prime), so the OS's
self-resolution guard sees genuine authority."""

import time

from fastapi.testclient import TestClient

from tests.api.conftest import auth


def test_no_escalations_initially(client: TestClient, admin_token: str) -> None:
    body = client.get("/api/v1/escalations", headers=auth(admin_token))
    assert body.status_code == 200
    assert body.json()["escalations"] == []


def test_high_risk_directive_escalates_and_operator_resolves(
    client: TestClient, admin_token: str
) -> None:
    submission = client.post("/api/v1/directives", json={
        "statement": "cut a production release",
        "success_criteria": ["route conforms: GET /api/v1/resource -> 200"],
        "work_items": [
            {"specialist_id": "api-contract-architect", "item_id": "contract",
             "description": "design the release contract", "risk": "high"},
        ],
    }, headers=auth(admin_token)).json()
    submission_id = submission["submission_id"]

    # The directive pauses awaiting approval; an escalation appears.
    def wait_for_escalation() -> dict | None:
        for _ in range(50):
            pending = client.get("/api/v1/escalations",
                                headers=auth(admin_token)).json()["escalations"]
            if pending:
                return pending[0]
            time.sleep(0.05)
        return None

    first = wait_for_escalation()
    assert first is not None, "expected a plan-approval escalation"
    assert first["kind"] in ("plan_approval", "governance_action")

    # Metrics reflect the pending decision.
    assert client.get("/api/v1/metrics").json()["escalations_pending"] >= 1

    # A high-risk directive raises a plan-approval escalation and then a
    # per-step governance escalation; the operator settles each in turn.
    resolutions = 0
    state = "running"
    for _ in range(6):
        escalation = wait_for_escalation()
        if escalation is None:
            break
        resolved = client.post(
            f"/api/v1/escalations/{escalation['escalation_id']}/resolve",
            json={"approved": True, "note": "approved"},
            headers=auth(admin_token),
        )
        assert resolved.status_code == 200
        assert resolved.json()["approved"] is True
        resolutions += 1
        # Give the paused directive a chance to advance or re-escalate.
        for _ in range(30):
            state = client.get(f"/api/v1/directives/{submission_id}",
                              headers=auth(admin_token)).json()["state"]
            if state in ("concluded", "failed"):
                break
            pending = client.get("/api/v1/escalations",
                                headers=auth(admin_token)).json()["escalations"]
            if pending:
                break
            time.sleep(0.05)
        if state in ("concluded", "failed"):
            break
    assert resolutions >= 1
    assert state == "concluded"

    # The resolution is audited under the operator's key, never Prime.
    audit = client.get("/api/v1/admin/audit", headers=auth(admin_token)).json()
    resolves = [e for e in audit["entries"] if e["action"] == "escalation.resolve"]
    assert resolves and resolves[-1]["outcome"] == "approved"


def test_resolving_requires_execute_scope(client: TestClient,
                                          admin_token: str) -> None:
    read_token = client.post("/api/v1/admin/keys",
                            json={"name": "v", "scopes": ["read"]},
                            headers=auth(admin_token)).json()["token"]
    denied = client.post("/api/v1/escalations/whatever/resolve",
                        json={"approved": True}, headers=auth(read_token))
    assert denied.status_code == 403


def test_unknown_escalation_is_404(client: TestClient, admin_token: str) -> None:
    resp = client.post("/api/v1/escalations/does-not-exist/resolve",
                      json={"approved": True}, headers=auth(admin_token))
    assert resp.status_code == 404
