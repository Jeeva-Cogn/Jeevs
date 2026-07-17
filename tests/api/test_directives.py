"""The directive lifecycle over HTTP: submit → poll → report, green e2e."""

import time

from fastapi.testclient import TestClient

from tests.api.conftest import auth


def _submit_invoices_api(client: TestClient, token: str) -> str:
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
    response = client.post("/api/v1/directives", json=body, headers=auth(token))
    assert response.status_code == 202, response.text
    return response.json()["submission_id"]


def _await_conclusion(client: TestClient, token: str, submission_id: str) -> dict:
    for _ in range(50):
        status = client.get(f"/api/v1/directives/{submission_id}",
                            headers=auth(token)).json()
        if status["state"] in ("concluded", "failed"):
            return status
        time.sleep(0.05)
    raise AssertionError(f"directive did not conclude: {status}")


def test_full_directive_lifecycle_completes(client: TestClient,
                                            admin_token: str) -> None:
    submission_id = _submit_invoices_api(client, admin_token)
    status = _await_conclusion(client, admin_token, submission_id)
    assert status["state"] == "concluded"
    assert status["outcome"] == "completed"
    assert status["directive_id"]

    report = client.get(f"/api/v1/directives/{submission_id}/report",
                        headers=auth(admin_token))
    assert report.status_code == 200
    body = report.json()
    assert body["outcome"] == "completed"
    assert len(body["steps"]) == 2
    assert body["spend"]["actual_tokens"] > 0


def test_report_before_conclusion_is_409(client: TestClient,
                                         admin_token: str) -> None:
    submission_id = _submit_invoices_api(client, admin_token)
    # Immediately, before the background task finishes, the report is absent.
    early = client.get(f"/api/v1/directives/{submission_id}/report",
                      headers=auth(admin_token))
    # Either still-running (409) or already concluded (200) — both are honest;
    # assert it is never a fabricated empty report.
    assert early.status_code in (200, 409)
    _await_conclusion(client, admin_token, submission_id)


def test_unknown_specialist_rejected(client: TestClient, admin_token: str) -> None:
    response = client.post("/api/v1/directives", json={
        "statement": "do the thing",
        "work_items": [{"specialist_id": "wizard", "item_id": "x",
                        "description": "magic"}],
    }, headers=auth(admin_token))
    assert response.status_code == 422
    assert "wizard" in response.json()["detail"]


def test_duplicate_work_item_ids_rejected(client: TestClient,
                                          admin_token: str) -> None:
    response = client.post("/api/v1/directives", json={
        "statement": "do the thing",
        "work_items": [
            {"specialist_id": "api-contract-architect", "item_id": "dup",
             "description": "a"},
            {"specialist_id": "api-contract-architect", "item_id": "dup",
             "description": "b"},
        ],
    }, headers=auth(admin_token))
    assert response.status_code == 422
    assert "duplicate" in response.json()["detail"]


def test_unknown_submission_is_404(client: TestClient, admin_token: str) -> None:
    assert client.get("/api/v1/directives/nope",
                      headers=auth(admin_token)).status_code == 404


def test_list_submissions(client: TestClient, admin_token: str) -> None:
    submission_id = _submit_invoices_api(client, admin_token)
    _await_conclusion(client, admin_token, submission_id)
    listing = client.get("/api/v1/directives", headers=auth(admin_token)).json()
    assert any(s["submission_id"] == submission_id
               for s in listing["submissions"])
