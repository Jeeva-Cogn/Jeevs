"""Service identities/signed requests, audit integrity, and API quotas."""

from datetime import UTC, datetime, timedelta

import pytest

from jeevs.persistence import InMemoryKeyValueStore, SqliteKeyValueStore
from jeevs.security import (
    IdentityError,
    IdentityRegistry,
    QuotaEnforcer,
    SecureAuditLog,
    sign_request,
)

# -- service identities / signed requests ---------------------------------------

async def test_issue_and_verify_signed_request() -> None:
    registry = IdentityRegistry(InMemoryKeyValueStore())
    identity, private = await registry.issue("worker-1", roles=("worker",))
    headers = sign_request(private, method="POST", path="/api/v1/tasks",
                           body=b'{"job":"x"}')
    verified = await registry.verify_request(
        identity.identity_id, method="POST", path="/api/v1/tasks",
        body=b'{"job":"x"}', **headers)
    assert verified.identity_id == identity.identity_id
    assert verified.roles == ("worker",)


async def test_tampered_request_rejected() -> None:
    registry = IdentityRegistry(InMemoryKeyValueStore())
    identity, private = await registry.issue("w", roles=())
    headers = sign_request(private, method="POST", path="/tasks", body=b"orig")
    with pytest.raises(IdentityError, match="signature does not verify"):
        await registry.verify_request(
            identity.identity_id, method="POST", path="/tasks",
            body=b"TAMPERED", **headers)


async def test_replay_protection_rejects_stale_timestamp() -> None:
    registry = IdentityRegistry(InMemoryKeyValueStore(), max_skew_seconds=60)
    identity, private = await registry.issue("w", roles=())
    old = (datetime.now(UTC) - timedelta(minutes=10)).isoformat()
    headers = sign_request(private, method="GET", path="/x", body=b"",
                           timestamp=old)
    with pytest.raises(IdentityError, match="stale"):
        await registry.verify_request(
            identity.identity_id, method="GET", path="/x", body=b"", **headers)


async def test_revoked_identity_rejected() -> None:
    registry = IdentityRegistry(InMemoryKeyValueStore())
    identity, private = await registry.issue("w", roles=())
    await registry.revoke(identity.identity_id)
    headers = sign_request(private, method="GET", path="/x", body=b"")
    with pytest.raises(IdentityError, match="revoked"):
        await registry.verify_request(
            identity.identity_id, method="GET", path="/x", body=b"", **headers)


async def test_private_key_is_not_stored() -> None:
    registry = IdentityRegistry(InMemoryKeyValueStore())
    identity, _private = await registry.issue("w", roles=())
    stored = await registry.get(identity.identity_id)
    # Only the public key persists.
    assert stored.public_key
    assert not hasattr(stored, "private_key")


# -- audit integrity ------------------------------------------------------------

async def test_hash_chain_verifies() -> None:
    log = SecureAuditLog(InMemoryKeyValueStore())
    for i in range(5):
        await log.record(actor="alice", action="secret.read",
                         resource=f"s{i}", outcome="ok")
    ok, broken = await log.verify_integrity()
    assert ok is True
    assert broken is None


async def test_tampering_breaks_the_chain(tmp_path) -> None:
    kv = SqliteKeyValueStore(tmp_path / "kv.db")
    log = SecureAuditLog(kv)
    await log.record(actor="a", action="x", resource="r1", outcome="ok")
    await log.record(actor="a", action="x", resource="r2", outcome="ok")
    await log.record(actor="a", action="x", resource="r3", outcome="ok")

    # Tamper with entry #2 directly in storage.
    doc = await kv.get("secure-audit", "000000000002")
    doc["outcome"] = "FORGED"
    await kv.put("secure-audit", "000000000002", doc)

    ok, broken = await log.verify_integrity()
    assert ok is False
    assert broken == 2


async def test_audit_survives_restart(tmp_path) -> None:
    kv = SqliteKeyValueStore(tmp_path / "kv.db")
    log = SecureAuditLog(kv)
    await log.record(actor="a", action="x", resource="r", outcome="ok")
    # A fresh log over the same store continues the chain.
    log2 = SecureAuditLog(SqliteKeyValueStore(tmp_path / "kv.db"))
    await log2.record(actor="b", action="y", resource="r2", outcome="ok")
    ok, _ = await log2.verify_integrity()
    assert ok is True
    assert len(await log2.entries()) == 2


# -- quotas ---------------------------------------------------------------------

async def test_quota_allows_then_refuses() -> None:
    quota = QuotaEnforcer(InMemoryKeyValueStore())
    quota.set_limit("api", limit=3, window_seconds=60)
    now = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    decisions = [await quota.check("api", "key-1", now=now) for _ in range(4)]
    assert [d.allowed for d in decisions] == [True, True, True, False]
    assert decisions[2].remaining == 0


async def test_quota_refused_call_does_not_consume() -> None:
    quota = QuotaEnforcer(InMemoryKeyValueStore())
    quota.set_limit("api", limit=1, window_seconds=60)
    now = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    assert (await quota.check("api", "k", now=now)).allowed is True
    assert (await quota.check("api", "k", now=now)).allowed is False
    # Usage stayed at the limit, not above it.
    assert await quota.usage("api", "k", now=now) == 1


async def test_quota_resets_next_window() -> None:
    quota = QuotaEnforcer(InMemoryKeyValueStore())
    quota.set_limit("api", limit=1, window_seconds=60)
    w1 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    w2 = datetime(2026, 1, 1, 12, 1, 0, tzinfo=UTC)   # next window
    assert (await quota.check("api", "k", now=w1)).allowed is True
    assert (await quota.check("api", "k", now=w1)).allowed is False
    assert (await quota.check("api", "k", now=w2)).allowed is True


async def test_quota_per_key_isolation() -> None:
    quota = QuotaEnforcer(InMemoryKeyValueStore())
    quota.set_limit("api", limit=1, window_seconds=60)
    now = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)
    assert (await quota.check("api", "alice", now=now)).allowed is True
    # bob has his own bucket.
    assert (await quota.check("api", "bob", now=now)).allowed is True
