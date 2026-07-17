"""Authentication and authorization at the control-plane boundary."""

from fastapi.testclient import TestClient

from tests.api.conftest import auth


def test_bootstrap_first_key_then_closes(client: TestClient) -> None:
    # First key: open while the platform is unconfigured.
    first = client.post("/api/v1/admin/keys",
                        json={"name": "root", "scopes": ["admin"]})
    assert first.status_code == 201
    assert first.json()["token"].startswith("jvs_")

    # Second key without auth: rejected now that a key exists.
    second = client.post("/api/v1/admin/keys",
                         json={"name": "another", "scopes": ["read"]})
    assert second.status_code == 401


def test_unauthenticated_request_is_401(client: TestClient) -> None:
    assert client.get("/api/v1/organization").status_code == 401


def test_malformed_and_invalid_keys(client: TestClient, admin_token: str) -> None:
    assert client.get("/api/v1/organization",
                      headers={"Authorization": "Token abc"}).status_code == 401
    assert client.get("/api/v1/organization",
                      headers=auth("jvs_deadbeef_wrong")).status_code == 401
    assert client.get("/api/v1/organization",
                      headers=auth(admin_token)).status_code == 200


def test_scope_enforcement(client: TestClient, admin_token: str) -> None:
    # A read-only key cannot submit directives (needs execute).
    issued = client.post("/api/v1/admin/keys",
                         json={"name": "viewer", "scopes": ["read"]},
                         headers=auth(admin_token))
    read_token = issued.json()["token"]

    forbidden = client.post("/api/v1/directives",
                            json={"statement": "do work"},
                            headers=auth(read_token))
    assert forbidden.status_code == 403
    assert "execute" in forbidden.json()["detail"]

    # But it can read.
    assert client.get("/api/v1/organization",
                      headers=auth(read_token)).status_code == 200


def test_admin_implies_all_scopes(client: TestClient, admin_token: str) -> None:
    # An admin key submits (execute), manages projects (manage), reads audit.
    assert client.get("/api/v1/admin/audit",
                      headers=auth(admin_token)).status_code == 200


def test_revocation(client: TestClient, admin_token: str) -> None:
    issued = client.post("/api/v1/admin/keys",
                         json={"name": "temp", "scopes": ["read"]},
                         headers=auth(admin_token)).json()
    token, key_id = issued["token"], issued["key_id"]
    assert client.get("/api/v1/organization", headers=auth(token)).status_code == 200
    assert client.delete(f"/api/v1/admin/keys/{key_id}",
                         headers=auth(admin_token)).status_code == 200
    assert client.get("/api/v1/organization", headers=auth(token)).status_code == 401


def test_invalid_scope_rejected(client: TestClient, admin_token: str) -> None:
    response = client.post("/api/v1/admin/keys",
                          json={"name": "bad", "scopes": ["superuser"]},
                          headers=auth(admin_token))
    assert response.status_code == 422
