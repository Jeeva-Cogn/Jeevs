"""Secrets management — encrypted at rest, rotatable, never exposed.

Encryption is Fernet (AES-128-CBC + HMAC-SHA256, from the ``cryptography``
package) — SEC-7: security machinery is never hand-rolled. The vault key
lives in a 0600 file under the state directory (or is injected for
deployments with an external KMS); ciphertext lives in the persistence
layer, so the database alone reveals nothing.

Exposure rules, structural:

- ``inventory()`` — the only listing operation — returns names and
  metadata, never values.
- ``reveal()`` exists for *composition* (building a provider client needs
  the token) and is deliberately not reachable from any API route: the
  control plane writes, rotates, and deletes secrets; it never reads them
  back out over HTTP.
- Rotation re-encrypts every secret under a fresh key and atomically
  replaces the key file; the old key never coexists with the new state.

Secrets are scoped by *environment* ("default", "production", "staging",
…), so one platform manages credentials per deployment target.
"""

from __future__ import annotations

import os
import re
from datetime import UTC, datetime
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from jeevs.persistence import KeyValueStore

_SECRETS_NS = "secrets"
_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


class SecretError(ValueError):
    """Unknown secret, invalid name, or an undecryptable record (wrong key)."""


def _entry_key(environment: str, name: str) -> str:
    return f"{environment}.{name}"


class SecretsVault:
    def __init__(self, kv: KeyValueStore, *, key_path: Path,
                 key: bytes | None = None) -> None:
        self._kv = kv
        self._key_path = Path(key_path)
        if key is not None:
            self._fernet = Fernet(key)
        else:
            self._fernet = Fernet(self._load_or_create_key())

    def _load_or_create_key(self) -> bytes:
        if self._key_path.is_file():
            return self._key_path.read_bytes().strip()
        self._key_path.parent.mkdir(parents=True, exist_ok=True)
        key = Fernet.generate_key()
        self._write_key(key)
        return key

    def _write_key(self, key: bytes) -> None:
        tmp = self._key_path.with_suffix(".tmp")
        tmp.write_bytes(key)
        os.chmod(tmp, 0o600)
        tmp.replace(self._key_path)

    @staticmethod
    def _check(environment: str, name: str) -> None:
        if not _NAME.match(environment):
            raise SecretError(f"invalid environment {environment!r}")
        if not _NAME.match(name):
            raise SecretError(f"invalid secret name {name!r}")

    async def store(self, name: str, value: str, *,
                    environment: str = "default", provider: str = "") -> None:
        self._check(environment, name)
        existing = await self._kv.get(_SECRETS_NS, _entry_key(environment, name))
        await self._kv.put(_SECRETS_NS, _entry_key(environment, name), {
            "ciphertext": self._fernet.encrypt(value.encode()).decode(),
            "environment": environment,
            "provider": provider,
            "created_at": (existing or {}).get(
                "created_at", datetime.now(UTC).isoformat()),
            "updated_at": datetime.now(UTC).isoformat(),
            "version": ((existing or {}).get("version", 0)) + 1,
        })

    async def reveal(self, name: str, *, environment: str = "default") -> str:
        """Decrypt for in-process composition only — no API route reaches

        this method."""
        self._check(environment, name)
        record = await self._kv.get(_SECRETS_NS, _entry_key(environment, name))
        if record is None:
            raise SecretError(f"no secret {name!r} in environment {environment!r}")
        try:
            return self._fernet.decrypt(record["ciphertext"].encode()).decode()
        except InvalidToken:
            raise SecretError(
                f"secret {name!r} cannot be decrypted with the current key "
                "(was the key file replaced without rotation?)"
            ) from None

    async def delete(self, name: str, *, environment: str = "default") -> bool:
        self._check(environment, name)
        return await self._kv.delete(_SECRETS_NS, _entry_key(environment, name))

    async def inventory(self, *, environment: str | None = None
                        ) -> list[dict[str, object]]:
        """Names and metadata only. Values never appear here."""
        rows = []
        for key in await self._kv.keys(_SECRETS_NS):
            record = await self._kv.get(_SECRETS_NS, key)
            if record is None:
                continue
            if environment and record["environment"] != environment:
                continue
            env, _, name = key.partition(".")
            rows.append({
                "name": name,
                "environment": env,
                "provider": record["provider"],
                "version": record["version"],
                "created_at": record["created_at"],
                "updated_at": record["updated_at"],
            })
        return rows

    async def rotate(self, *, new_key: bytes | None = None) -> int:
        """Re-encrypt everything under a fresh key; returns the count."""
        replacement = new_key or Fernet.generate_key()
        new_fernet = Fernet(replacement)
        count = 0
        for key in await self._kv.keys(_SECRETS_NS):
            record = await self._kv.get(_SECRETS_NS, key)
            if record is None:
                continue
            try:
                plaintext = self._fernet.decrypt(record["ciphertext"].encode())
            except InvalidToken:
                raise SecretError(
                    f"rotation aborted: entry {key!r} cannot be decrypted "
                    "with the current key"
                ) from None
            record["ciphertext"] = new_fernet.encrypt(plaintext).decode()
            record["updated_at"] = datetime.now(UTC).isoformat()
            await self._kv.put(_SECRETS_NS, key, record)
            count += 1
        self._write_key(replacement)
        self._fernet = new_fernet
        return count


def generate_vault_key() -> bytes:
    """For deployments injecting their own key material."""
    return Fernet.generate_key()


def redacted(value: str) -> str:
    """The only way a secret-shaped string should ever appear in output."""
    return f"…{value[-4:]} ({len(value)} chars)" if len(value) > 8 else "•••"
