"""Admin surface: secrets (never exposed), settings (versioned), audit."""

from fastapi.testclient import TestClient

from tests.api.conftest import auth


def test_secret_lifecycle_never_exposes_value(client: TestClient,
                                              admin_token: str) -> None:
    stored = client.put("/api/v1/admin/secrets", json={
        "name": "anthropic-api-key", "value": "sk-ant-super-secret-value",
        "environment": "production", "provider": "anthropic",
    }, headers=auth(admin_token))
    assert stored.status_code == 200

    listing = client.get("/api/v1/admin/secrets", headers=auth(admin_token))
    assert listing.status_code == 200
    body = listing.text
    # The value must appear nowhere in the listing — metadata only.
    assert "sk-ant-super-secret-value" not in body
    secret = listing.json()["secrets"][0]
    assert secret["name"] == "anthropic-api-key"
    assert secret["provider"] == "anthropic"
    assert "value" not in secret and "ciphertext" not in secret

    # There is no route that returns a secret value at all.
    assert client.get("/api/v1/admin/secrets/production/anthropic-api-key",
                      headers=auth(admin_token)).status_code == 405


def test_secret_rotation_and_delete(client: TestClient, admin_token: str) -> None:
    client.put("/api/v1/admin/secrets",
               json={"name": "token", "value": "v1"}, headers=auth(admin_token))
    rotated = client.post("/api/v1/admin/secrets/rotate", headers=auth(admin_token))
    assert rotated.status_code == 200 and rotated.json()["rotated"] == 1

    # After rotation the platform still decrypts (composition path).
    import asyncio
    platform = client.app.state.platform
    assert asyncio.run(platform.secrets.reveal("token")) == "v1"

    deleted = client.delete("/api/v1/admin/secrets/default/token",
                           headers=auth(admin_token))
    assert deleted.status_code == 200


def test_secrets_require_manage_scope(client: TestClient, admin_token: str) -> None:
    read_token = client.post("/api/v1/admin/keys",
                            json={"name": "v", "scopes": ["read"]},
                            headers=auth(admin_token)).json()["token"]
    assert client.get("/api/v1/admin/secrets",
                      headers=auth(read_token)).status_code == 403


def test_settings_are_versioned(client: TestClient, admin_token: str) -> None:
    first = client.put("/api/v1/admin/settings", json={
        "scope": "global", "scope_id": "global",
        "values": {"default_model": "claude-opus-4-8"},
    }, headers=auth(admin_token))
    assert first.json()["version"] == 1

    second = client.put("/api/v1/admin/settings", json={
        "scope": "global", "scope_id": "global",
        "values": {"max_active_directives": 5},
    }, headers=auth(admin_token))
    assert second.json()["version"] == 2
    assert second.json()["values"]["default_model"] == "claude-opus-4-8"

    current = client.get("/api/v1/admin/settings/global/global",
                        headers=auth(admin_token))
    assert current.json()["version"] == 2


def test_invalid_settings_scope_rejected(client: TestClient,
                                         admin_token: str) -> None:
    response = client.put("/api/v1/admin/settings", json={
        "scope": "galaxy", "scope_id": "x", "values": {},
    }, headers=auth(admin_token))
    assert response.status_code == 422


def test_audit_log_records_mutations(client: TestClient, admin_token: str) -> None:
    client.put("/api/v1/admin/secrets",
               json={"name": "audited", "value": "x"}, headers=auth(admin_token))
    audit = client.get("/api/v1/admin/audit", headers=auth(admin_token)).json()
    actions = {e["action"] for e in audit["entries"]}
    assert "secret.store" in actions
    assert "key.issue" in actions
    # The stored secret value never appears in the audit trail.
    assert all("value" not in e.get("detail", "") or "audited" in e["resource"]
               for e in audit["entries"])
    assert not any(e.get("detail") == "x" for e in audit["entries"])
