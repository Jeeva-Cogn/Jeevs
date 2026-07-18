"""End-to-end enterprise security: identity → signed request → RBAC → audit.

A realistic authenticated call exercises every 6G component together over one
durable store: a service identity signs a request, the registry authenticates
it (with replay protection), the access controller authorizes the action
(RBAC ∧ no-ABAC-deny), and every decision is written to the tamper-evident
audit log whose integrity is then verified.
"""

from datetime import UTC, datetime, timedelta

import pytest

from jeevs.persistence import SqliteKeyValueStore
from jeevs.security import (
    AccessController,
    AccessRequest,
    IdentityError,
    IdentityRegistry,
    RoleRegistry,
    SecureAuditLog,
    sign_request,
)


@pytest.fixture
def kv(tmp_path):
    return SqliteKeyValueStore(tmp_path / "security.db")


async def test_authenticated_authorized_call_is_audited(kv) -> None:
    identities = IdentityRegistry(kv, max_skew_seconds=30)
    audit = SecureAuditLog(kv)

    roles = RoleRegistry()
    roles.define_role("deployer", ("deploy:create", "deploy:read"))
    identity, private_hex = await identities.issue("ci-bot", roles=("deployer",))
    roles.assign(identity.identity_id, "deployer")

    access = AccessController(roles)

    # The client signs a real request with its private key.
    method, path, body = "POST", "/api/v1/deploys", b'{"target":"prod"}'
    headers = sign_request(private_hex, method=method, path=path, body=body)

    # The server authenticates the signature...
    authed = await identities.verify_request(
        identity.identity_id, method=method, path=path, body=body, **headers)
    assert authed.identity_id == identity.identity_id

    # ...then authorizes the action, and records the outcome.
    decision = access.authorize(
        AccessRequest(principal=identity.identity_id, action="deploy:create"))
    assert decision.allowed is True
    await audit.record(actor=identity.identity_id, action="deploy:create",
                       resource=path, outcome="allowed")

    ok, broken = await audit.verify_integrity()
    assert ok is True and broken is None
    assert [e.outcome for e in await audit.entries()] == ["allowed"]


async def test_forged_signature_is_rejected(kv) -> None:
    identities = IdentityRegistry(kv, max_skew_seconds=30)
    identity, _ = await identities.issue("svc", roles=())

    ts = datetime.now(UTC).isoformat()
    with pytest.raises(IdentityError, match="signature does not verify"):
        await identities.verify_request(
            identity.identity_id, method="GET", path="/x", body=b"",
            timestamp=ts, nonce="n", signature="00" * 64)


async def test_stale_request_is_rejected_as_replay(kv) -> None:
    identities = IdentityRegistry(kv, max_skew_seconds=30)
    identity, private_hex = await identities.issue("svc", roles=())

    old_ts = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    headers = sign_request(private_hex, method="GET", path="/x", body=b"",
                           timestamp=old_ts, nonce="n")
    with pytest.raises(IdentityError, match="stale"):
        await identities.verify_request(
            identity.identity_id, method="GET", path="/x", body=b"", **headers)


async def test_revoked_identity_and_unauthorized_action_are_denied(kv) -> None:
    identities = IdentityRegistry(kv, max_skew_seconds=30)
    roles = RoleRegistry()
    roles.define_role("reader", ("deploy:read",))
    access = AccessController(roles)

    identity, private_hex = await identities.issue("svc", roles=("reader",))
    roles.assign(identity.identity_id, "reader")

    # Authorized to read, but not to create — RBAC denies fail-closed.
    denied = access.authorize(
        AccessRequest(principal=identity.identity_id, action="deploy:create"))
    assert denied.allowed is False

    # After revocation, even a valid signature no longer authenticates.
    assert await identities.revoke(identity.identity_id) is True
    headers = sign_request(private_hex, method="GET", path="/x", body=b"")
    with pytest.raises(IdentityError, match="revoked"):
        await identities.verify_request(
            identity.identity_id, method="GET", path="/x", body=b"", **headers)


async def test_audit_chain_detects_tampering(kv) -> None:
    audit = SecureAuditLog(kv)
    await audit.record(actor="a", action="x", resource="r", outcome="allowed")
    await audit.record(actor="b", action="y", resource="r", outcome="denied")
    ok, broken = await audit.verify_integrity()
    assert ok is True and broken is None

    # Tamper with the first stored entry directly in the KV store.
    key = sorted(await kv.keys("secure-audit"))[0]
    doc = await kv.get("secure-audit", key)
    doc["actor"] = "attacker"  # rewrite who performed the action
    await kv.put("secure-audit", key, doc)

    ok, broken = await audit.verify_integrity()
    assert ok is False
    assert broken == 1
