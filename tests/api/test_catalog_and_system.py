"""Catalog inspection, system health/metrics, projects, sessions."""

from fastapi.testclient import TestClient

from tests.api.conftest import auth


def test_root_and_health_are_open(client: TestClient) -> None:
    assert client.get("/").json()["api"] == "/api/v1"
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    body = health.json()
    assert body["started"] is True
    assert body["plugins"]["total"] == 15
    assert body["plugins"]["unavailable"] == []
    assert body["backend"] == "sqlite"


def test_metrics(client: TestClient) -> None:
    metrics = client.get("/api/v1/metrics").json()
    assert "submissions" in metrics
    assert metrics["escalations_pending"] == 0


def test_organization_catalog(client: TestClient, admin_token: str) -> None:
    org = client.get("/api/v1/organization", headers=auth(admin_token)).json()
    assert org["count"] == 35
    ids = {s["specialist_id"] for s in org["specialists"]}
    assert "api-contract-architect" in ids

    detail = client.get("/api/v1/organization/api-contract-architect",
                       headers=auth(admin_token)).json()
    assert detail["task_class"]
    assert detail["escalation_path"][-1] == "operator"

    assert client.get("/api/v1/organization/nobody",
                      headers=auth(admin_token)).status_code == 404


def test_skills_catalog(client: TestClient, admin_token: str) -> None:
    skills = client.get("/api/v1/skills", headers=auth(admin_token)).json()
    assert len(skills["skills"]) >= 35
    a_skill = skills["skills"][0]["skill_id"]
    detail = client.get(f"/api/v1/skills/{a_skill}",
                       headers=auth(admin_token)).json()
    assert detail["sections"]
    assert client.get("/api/v1/skills/no-such-skill",
                      headers=auth(admin_token)).status_code == 404


def test_plugins_catalog_reports_health(client: TestClient,
                                        admin_token: str) -> None:
    plugins = client.get("/api/v1/plugins", headers=auth(admin_token)).json()
    assert len(plugins["plugins"]) == 15
    assert all(p["available"] for p in plugins["plugins"])


def test_project_workspace_session_flow(client: TestClient,
                                        admin_token: str) -> None:
    workspace = client.post("/api/v1/workspaces", json={"name": "Invoice App"},
                           headers=auth(admin_token))
    assert workspace.status_code == 201
    workspace_id = workspace.json()["workspace_id"]

    project = client.post("/api/v1/projects", json={
        "name": "Invoice API", "repository": "jeeva-dev06/invoice-api",
        "workspace_id": workspace_id, "tags": ["fastapi"],
    }, headers=auth(admin_token))
    assert project.status_code == 201
    project_id = project.json()["project_id"]

    # Duplicate name conflicts.
    assert client.post("/api/v1/projects", json={"name": "Invoice API"},
                       headers=auth(admin_token)).status_code == 409

    # Read-back and archive the project.
    assert client.get(f"/api/v1/projects/{project_id}",
                      headers=auth(admin_token)).json()["repository"] == \
        "jeeva-dev06/invoice-api"
    assert client.get("/api/v1/projects/ghost",
                      headers=auth(admin_token)).status_code == 404

    session = client.post("/api/v1/sessions", json={"project_id": project_id},
                         headers=auth(admin_token))
    assert session.status_code == 201
    session_id = session.json()["session_id"]

    # Read-back the session.
    assert client.get(f"/api/v1/sessions/{session_id}",
                      headers=auth(admin_token)).json()["project_id"] == project_id

    # Checkpoint and recover.
    checkpoint = client.post(f"/api/v1/sessions/{session_id}/checkpoint",
                            json={"payload": {"cursor": "step-2"}},
                            headers=auth(admin_token))
    assert checkpoint.json()["version"] == 1
    recovered = client.get(f"/api/v1/sessions/{session_id}/recover",
                          headers=auth(admin_token)).json()
    assert recovered["checkpoint"]["payload"] == {"cursor": "step-2"}

    # Close, then checkpoint is rejected.
    assert client.post(f"/api/v1/sessions/{session_id}/close",
                       headers=auth(admin_token)).status_code == 200
    assert client.post(f"/api/v1/sessions/{session_id}/checkpoint",
                       json={"payload": {}},
                       headers=auth(admin_token)).status_code == 409

    # Archive the project.
    archived = client.post(f"/api/v1/projects/{project_id}/archive",
                          headers=auth(admin_token))
    assert archived.status_code == 200 and archived.json()["status"] == "archived"
    active = client.get("/api/v1/projects", headers=auth(admin_token)).json()
    assert project_id not in {p["project_id"] for p in active["projects"]}
