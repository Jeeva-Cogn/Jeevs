"""Enterprise readiness — production deployment for real organizations.

Composes the frozen security, persistence, and audit layers into the surfaces
an enterprise deployment needs, without replacing any of them:

- :mod:`.secret_backends` — external secret managers (Vault/AWS/Azure/GCP) as
  real adapters that are honest when their SDK/credentials are absent, plus a
  working local backend over the encrypted SecretsVault.
- :mod:`.tenancy` — organizations, teams, memberships, and tenant-isolated
  storage namespaces over the durable KV and RBAC.

Everything here is additive composition; the security model itself is
unchanged.
"""

from jeevs.enterprise.secret_backends import (
    AwsSecretsManagerBackend,
    AzureKeyVaultBackend,
    BackendStatus,
    GcpSecretManagerBackend,
    HashicorpVaultBackend,
    LocalSecretBackend,
    SecretBackend,
    SecretBackendError,
    available_backends,
)
from jeevs.enterprise.tenancy import (
    ROLES,
    Membership,
    Organization,
    Team,
    TenancyError,
    TenancyRegistry,
    tenant_namespace,
)

__all__ = [
    "ROLES",
    "AwsSecretsManagerBackend",
    "AzureKeyVaultBackend",
    "BackendStatus",
    "GcpSecretManagerBackend",
    "HashicorpVaultBackend",
    "LocalSecretBackend",
    "Membership",
    "Organization",
    "SecretBackend",
    "SecretBackendError",
    "TenancyError",
    "TenancyRegistry",
    "Team",
    "available_backends",
    "tenant_namespace",
]
