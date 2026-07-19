"""Enterprise readiness: secret backends and multi-tenant isolation.

The secret backends must work locally (over the encrypted vault) and be honest
when a cloud SDK is absent — never fake a secret. Tenancy must isolate tenants
(one org's storage namespace never collides with another's) and enforce the
role hierarchy.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest

from jeevs.enterprise import (
    AwsSecretsManagerBackend,
    AzureKeyVaultBackend,
    GcpSecretManagerBackend,
    HashicorpVaultBackend,
    LocalSecretBackend,
    SecretBackendError,
    TenancyError,
    TenancyRegistry,
    available_backends,
    tenant_namespace,
)
from jeevs.persistence import InMemoryKeyValueStore
from jeevs.platform.secrets import SecretsVault

# -- secret backends ---------------------------------------------------------

def test_available_backends_reports_every_manager() -> None:
    names = {b.name for b in available_backends()}
    assert names == {"vault", "aws", "azure", "gcp"}
    for backend in available_backends():
        assert backend.install_hint.startswith("pip install")
        assert isinstance(backend.installed, bool)


async def test_local_backend_stores_and_reveals() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        vault = SecretsVault(InMemoryKeyValueStore(),
                             key_path=Path(tmp) / "vault.key")
        backend = LocalSecretBackend(vault)
        await backend.set_secret("api-key", "s3cr3t-value")
        assert await backend.get_secret("api-key") == "s3cr3t-value"
        with pytest.raises(SecretBackendError):
            await backend.get_secret("nonexistent")


async def test_local_backend_rotation_preserves_secrets() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        vault = SecretsVault(InMemoryKeyValueStore(),
                             key_path=Path(tmp) / "vault.key")
        backend = LocalSecretBackend(vault)
        await backend.set_secret("token", "keep-me")
        await backend.rotate()
        assert await backend.get_secret("token") == "keep-me"


@pytest.mark.parametrize("factory,needle", [
    (lambda: HashicorpVaultBackend(), "Vault client not installed"),
    (lambda: AwsSecretsManagerBackend(), "AWS SDK not installed"),
    (lambda: AzureKeyVaultBackend("https://x.vault.azure.net"),
     "Azure Key Vault SDK not installed"),
    (lambda: GcpSecretManagerBackend("proj"), "GCP Secret Manager SDK not installed"),
])
def test_cloud_backend_is_honest_when_sdk_missing(factory, needle) -> None:
    with pytest.raises(SecretBackendError) as info:
        factory()
    assert needle in str(info.value)
    assert "pip install" in str(info.value)


# -- tenancy / isolation -----------------------------------------------------

@pytest.fixture
def registry():
    return TenancyRegistry(InMemoryKeyValueStore())


async def test_organizations_teams_and_members(registry) -> None:
    await registry.create_organization("Acme", org_id="acme")
    await registry.add_team("acme", "Platform", team_id="plat")
    await registry.add_member("acme", "alice", role="owner")
    await registry.add_member("acme", "bob", role="member")

    assert {m.user_id for m in await registry.members("acme")} == {"alice", "bob"}
    assert [t.name for t in await registry.teams("acme")] == ["Platform"]
    assert await registry.role_of("acme", "alice") == "owner"


async def test_role_hierarchy(registry) -> None:
    await registry.create_organization("Acme", org_id="acme")
    await registry.add_member("acme", "alice", role="owner")
    await registry.add_member("acme", "bob", role="member")
    assert await registry.has_at_least("acme", "alice", "admin") is True
    assert await registry.has_at_least("acme", "bob", "admin") is False
    assert await registry.has_at_least("acme", "bob", "member") is True


async def test_tenants_are_isolated(registry) -> None:
    await registry.create_organization("Acme", org_id="acme")
    await registry.create_organization("Globex", org_id="globex")
    await registry.add_member("acme", "alice", role="owner")

    # A member of one org is not a member of another.
    assert await registry.is_member("acme", "alice") is True
    assert await registry.is_member("globex", "alice") is False

    # Storage namespaces never collide across tenants.
    assert tenant_namespace("acme", "memory") != tenant_namespace("globex", "memory")
    assert tenant_namespace("acme", "memory") == "tenant.acme.memory"

    # Listing one tenant's members never returns another's.
    await registry.add_member("globex", "carol", role="owner")
    acme_members = {m.user_id for m in await registry.members("acme")}
    assert "carol" not in acme_members


async def test_invalid_operations_are_rejected(registry) -> None:
    with pytest.raises(TenancyError):
        await registry.add_team("missing-org", "Team")
    await registry.create_organization("Acme", org_id="acme")
    with pytest.raises(TenancyError):
        await registry.add_member("acme", "x", role="superuser")
    with pytest.raises(TenancyError):
        await registry.create_organization("Dup", org_id="acme")
    with pytest.raises(TenancyError):
        tenant_namespace("Invalid Org ID!", "memory")


async def test_grant_rbac_is_tenant_scoped(registry) -> None:
    from jeevs.security import AccessController, AccessRequest, RoleRegistry
    roles = RoleRegistry()
    roles.define_role("org:acme", ("project:read",))
    await registry.create_organization("Acme", org_id="acme")
    await registry.add_member("acme", "alice", role="admin")
    registry.grant_rbac(roles, "acme", "alice")

    controller = AccessController(roles)
    granted = controller.authorize(
        AccessRequest(principal="acme:alice", action="project:read"))
    assert granted.allowed
    # A different tenant's principal has no such grant.
    denied = controller.authorize(
        AccessRequest(principal="globex:mallory", action="project:read"))
    assert not denied.allowed
