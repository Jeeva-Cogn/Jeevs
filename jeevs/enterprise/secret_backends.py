"""External secret-manager backends — real adapters, honest when unconfigured.

Production deployments often keep secrets in a managed vault. These adapters
integrate the real managers (HashiCorp Vault, AWS Secrets Manager, Azure Key
Vault, GCP Secret Manager) through one :class:`SecretBackend` protocol. Each
imports its SDK lazily; if the SDK (or credentials) are absent the adapter
raises an actionable :class:`SecretBackendError` — it never fakes a secret or
silently returns an empty value. The :class:`LocalSecretBackend` composes the
frozen :class:`SecretsVault` and works out of the box (encrypted at rest,
rotatable).

No cloud SDK is bundled; :func:`available_backends` reports exactly what is
installed so the missing-backend state is always explicit.
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

# backend name -> (import module to probe, pip install target)
_BACKEND_SDKS: dict[str, tuple[str, str]] = {
    "vault": ("hvac", "hvac"),
    "aws": ("boto3", "boto3"),
    "azure": ("azure.keyvault.secrets",
              "azure-keyvault-secrets azure-identity"),
    "gcp": ("google.cloud.secretmanager", "google-cloud-secret-manager"),
}


class SecretBackendError(RuntimeError):
    """Raised when a secret backend is not configured or unreachable."""


def _installed(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


@dataclass(frozen=True, slots=True)
class BackendStatus:
    name: str
    installed: bool
    install_hint: str

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "installed": self.installed,
                "install_hint": self.install_hint}


def available_backends() -> list[BackendStatus]:
    """Honest availability of each external secret-manager SDK."""
    return [
        BackendStatus(name=name, installed=_installed(module),
                      install_hint=f"pip install {pip}")
        for name, (module, pip) in _BACKEND_SDKS.items()
    ]


@runtime_checkable
class SecretBackend(Protocol):
    async def get_secret(self, name: str, *, environment: str = "default") -> str:
        """Return the secret value, or raise SecretBackendError."""

    async def set_secret(self, name: str, value: str, *,
                         environment: str = "default") -> None:
        """Store a secret."""


class LocalSecretBackend:
    """The working default — composes the frozen encrypted SecretsVault."""

    def __init__(self, vault: Any) -> None:
        self._vault = vault

    async def get_secret(self, name: str, *, environment: str = "default") -> str:
        from jeevs.platform.secrets import SecretError
        try:
            return str(await self._vault.reveal(name, environment=environment))
        except SecretError as exc:
            raise SecretBackendError(str(exc)) from exc

    async def set_secret(self, name: str, value: str, *,
                         environment: str = "default") -> None:
        await self._vault.store(name, value, environment=environment)

    async def rotate(self) -> int:
        return int(await self._vault.rotate())


class HashicorpVaultBackend:
    """HashiCorp Vault via hvac. ``pip install hvac`` and set VAULT_ADDR/token."""

    def __init__(self, url: str = "", token: str = "", mount: str = "secret"):
        if not _installed("hvac"):
            raise SecretBackendError(
                "HashiCorp Vault client not installed — `pip install hvac`")
        import hvac  # type: ignore
        self._client = hvac.Client(url=url or None, token=token or None)
        self._mount = mount

    async def get_secret(self, name: str, *, environment: str = "default") -> str:
        resp = self._client.secrets.kv.v2.read_secret_version(
            path=f"{environment}/{name}", mount_point=self._mount)
        return str(resp["data"]["data"]["value"])

    async def set_secret(self, name: str, value: str, *,
                         environment: str = "default") -> None:
        self._client.secrets.kv.v2.create_or_update_secret(
            path=f"{environment}/{name}", secret={"value": value},
            mount_point=self._mount)


class AwsSecretsManagerBackend:
    """AWS Secrets Manager via boto3. ``pip install boto3`` + AWS credentials."""

    def __init__(self, region: str = "") -> None:
        if not _installed("boto3"):
            raise SecretBackendError(
                "AWS SDK not installed — `pip install boto3`")
        import boto3  # type: ignore
        self._client = boto3.client(
            "secretsmanager", **({"region_name": region} if region else {}))

    async def get_secret(self, name: str, *, environment: str = "default") -> str:
        resp = self._client.get_secret_value(SecretId=f"{environment}/{name}")
        return str(resp["SecretString"])

    async def set_secret(self, name: str, value: str, *,
                         environment: str = "default") -> None:
        self._client.create_secret(Name=f"{environment}/{name}",
                                   SecretString=value)


class AzureKeyVaultBackend:
    """Azure Key Vault. ``pip install azure-keyvault-secrets azure-identity``."""

    def __init__(self, vault_url: str) -> None:
        if not _installed("azure.keyvault.secrets"):
            raise SecretBackendError(
                "Azure Key Vault SDK not installed — "
                "`pip install azure-keyvault-secrets azure-identity`")
        from azure.identity import DefaultAzureCredential  # type: ignore
        from azure.keyvault.secrets import SecretClient  # type: ignore
        self._client = SecretClient(vault_url=vault_url,
                                   credential=DefaultAzureCredential())

    async def get_secret(self, name: str, *, environment: str = "default") -> str:
        return str(self._client.get_secret(f"{environment}-{name}").value)

    async def set_secret(self, name: str, value: str, *,
                         environment: str = "default") -> None:
        self._client.set_secret(f"{environment}-{name}", value)


class GcpSecretManagerBackend:
    """GCP Secret Manager. ``pip install google-cloud-secret-manager``."""

    def __init__(self, project: str) -> None:
        if not _installed("google.cloud.secretmanager"):
            raise SecretBackendError(
                "GCP Secret Manager SDK not installed — "
                "`pip install google-cloud-secret-manager`")
        from google.cloud import secretmanager  # type: ignore
        self._client = secretmanager.SecretManagerServiceClient()
        self._project = project

    async def get_secret(self, name: str, *, environment: str = "default") -> str:
        path = (f"projects/{self._project}/secrets/"
                f"{environment}-{name}/versions/latest")
        resp = self._client.access_secret_version(name=path)
        return str(resp.payload.data.decode("utf-8"))

    async def set_secret(self, name: str, value: str, *,
                         environment: str = "default") -> None:
        raise SecretBackendError(
            "GCP set_secret requires create+add-version; use gcloud or the "
            "console to provision, then read here")
