"""Configuration management — layered, versioned control-plane settings.

Distinct from :mod:`jeevs.config` (the OS's boot-time, schema-validated
configuration, frozen since Phase 1): these are the *operational* settings
the control plane manages at runtime — defaults, per-workspace and
per-project overrides, per-user preferences, and provider configuration —
persisted, versioned, and merged in a fixed precedence order:

    global  <  workspace  <  project  <  user

(``provider`` settings are per-provider configuration documents, read
directly rather than merged — a provider's base URL doesn't cascade.)

Every write is versioned: the current document carries its version number,
and the full history is retained so any change can be inspected and
reverted deliberately.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from jeevs.persistence import KeyValueStore

SETTING_SCOPES: tuple[str, ...] = (
    "global", "workspace", "project", "user", "provider",
)
_MERGE_ORDER: tuple[str, ...] = ("global", "workspace", "project", "user")
_NS = "settings"
_HISTORY_NS = "settings-history"
GLOBAL_ID = "global"


class SettingsError(ValueError):
    """Unknown scope or malformed settings operation."""


def _key(scope: str, scope_id: str) -> str:
    return f"{scope}.{scope_id}"


class SettingsService:
    def __init__(self, kv: KeyValueStore) -> None:
        self._kv = kv

    @staticmethod
    def _check(scope: str) -> None:
        if scope not in SETTING_SCOPES:
            raise SettingsError(
                f"unknown scope {scope!r}; valid: {', '.join(SETTING_SCOPES)}"
            )

    async def get(self, scope: str, scope_id: str = GLOBAL_ID) -> dict[str, Any]:
        self._check(scope)
        record = await self._kv.get(_NS, _key(scope, scope_id))
        return dict(record["values"]) if record else {}

    async def describe(self, scope: str,
                       scope_id: str = GLOBAL_ID) -> dict[str, Any]:
        self._check(scope)
        record = await self._kv.get(_NS, _key(scope, scope_id))
        return record or {"values": {}, "version": 0, "updated_at": None}

    async def set(self, scope: str, scope_id: str,
                  updates: dict[str, Any]) -> dict[str, Any]:
        """Merge ``updates`` into the scope document (``None`` deletes a

        key); bumps the version and appends the new state to history."""
        self._check(scope)
        record = await self._kv.get(_NS, _key(scope, scope_id)) or {
            "values": {}, "version": 0,
        }
        values = dict(record["values"])
        for key, value in updates.items():
            if value is None:
                values.pop(key, None)
            else:
                values[key] = value
        version = record["version"] + 1
        updated = {
            "values": values,
            "version": version,
            "updated_at": datetime.now(UTC).isoformat(),
        }
        await self._kv.put(_NS, _key(scope, scope_id), updated)
        await self._kv.put(
            _HISTORY_NS, f"{_key(scope, scope_id)}.{version:06d}", updated,
        )
        return updated

    async def history(self, scope: str, scope_id: str = GLOBAL_ID,
                      *, limit: int = 20) -> list[dict[str, Any]]:
        self._check(scope)
        prefix = f"{_key(scope, scope_id)}."
        keys = [k for k in await self._kv.keys(_HISTORY_NS)
                if k.startswith(prefix)]
        rows = []
        for key in keys[-limit:]:
            record = await self._kv.get(_HISTORY_NS, key)
            if record is not None:
                rows.append(record)
        return rows

    async def effective(self, *, workspace: str = "", project: str = "",
                        user: str = "") -> dict[str, Any]:
        """The merged view a request actually operates under."""
        ids = {"global": GLOBAL_ID, "workspace": workspace,
               "project": project, "user": user}
        merged: dict[str, Any] = {}
        for scope in _MERGE_ORDER:
            scope_id = ids[scope]
            if not scope_id:
                continue
            merged.update(await self.get(scope, scope_id))
        return merged
