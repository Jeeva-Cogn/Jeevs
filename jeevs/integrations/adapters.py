"""Concrete integration adapters — real clients, honest when unconfigured.

Each adapter implements the common contract. HTTP-based integrations (GitHub,
Slack) use httpx (installed) and are *usable* with real credentials + network;
without a token/URL they honestly report ``configured=False``. Database
integrations lazily import their driver and raise an actionable
:class:`IntegrationError` when it is absent — they never pretend to connect.

The list of adapters here is representative, not exhaustive; every one follows
the same pattern, so adding GitLab/Bitbucket/Jira/Linear/Teams/Mongo/etc. is a
copy of this shape with a different client. See ``docs/enterprise/integrations.md``.
"""

from __future__ import annotations

import importlib.util
from typing import Any

from jeevs.integrations.base import (
    IntegrationConfig,
    IntegrationError,
    IntegrationHealth,
)


def _installed(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


class GitHubIntegration:
    """GitHub REST via httpx. Configured with a personal-access / app token."""

    name = "github"

    def __init__(self, token: str = "",
                 base_url: str = "https://api.github.com",
                 config: IntegrationConfig | None = None) -> None:
        self._token = token
        self._base_url = base_url
        self.config = config or IntegrationConfig()

    def configured(self) -> bool:
        return bool(self._token) and _installed("httpx")

    def health(self) -> IntegrationHealth:
        if not _installed("httpx"):
            return IntegrationHealth(self.name, False, None,
                                     "httpx not installed (pip install httpx)")
        if not self._token:
            return IntegrationHealth(self.name, False, None,
                                     "no token configured (set a GitHub token)")
        return IntegrationHealth(self.name, True, None,
                                 "configured; reachability not checked offline")

    async def get_authenticated_user(self) -> dict[str, Any]:
        """Real call — requires a token and network."""
        if not self.configured():
            raise IntegrationError("GitHub is not configured (token missing)")
        import httpx
        headers = {"Authorization": f"Bearer {self._token}",
                   "Accept": "application/vnd.github+json"}
        async with httpx.AsyncClient(base_url=self._base_url,
                                     timeout=self.config.timeout_seconds) as client:
            resp = await client.get("/user", headers=headers)
            resp.raise_for_status()
            return dict(resp.json())


class SlackIntegration:
    """Slack via an incoming-webhook URL (httpx)."""

    name = "slack"

    def __init__(self, webhook_url: str = "",
                 config: IntegrationConfig | None = None) -> None:
        self._webhook_url = webhook_url
        self.config = config or IntegrationConfig()

    def configured(self) -> bool:
        return bool(self._webhook_url) and _installed("httpx")

    def health(self) -> IntegrationHealth:
        if not self._webhook_url:
            return IntegrationHealth(self.name, False, None,
                                     "no webhook URL configured")
        return IntegrationHealth(self.name, True, None,
                                 "configured; reachability not checked offline")

    async def post_message(self, text: str) -> None:
        if not self.configured():
            raise IntegrationError("Slack is not configured (webhook missing)")
        import httpx
        async with httpx.AsyncClient(timeout=self.config.timeout_seconds) as client:
            resp = await client.post(self._webhook_url, json={"text": text})
            resp.raise_for_status()


class PostgresIntegration:
    """PostgreSQL via psycopg. ``pip install psycopg[binary]`` + a DSN."""

    name = "postgres"

    def __init__(self, dsn: str = "",
                 config: IntegrationConfig | None = None) -> None:
        self._dsn = dsn
        self.config = config or IntegrationConfig()

    def configured(self) -> bool:
        return bool(self._dsn) and _installed("psycopg")

    def health(self) -> IntegrationHealth:
        if not _installed("psycopg"):
            return IntegrationHealth(
                self.name, False, None,
                "psycopg not installed (pip install 'psycopg[binary]')")
        if not self._dsn:
            return IntegrationHealth(self.name, False, None, "no DSN configured")
        return IntegrationHealth(self.name, True, None,
                                 "configured; connection not opened offline")

    def connect(self) -> Any:
        if not _installed("psycopg"):
            raise IntegrationError(
                "psycopg not installed — `pip install 'psycopg[binary]'`")
        if not self._dsn:
            raise IntegrationError("PostgreSQL DSN not configured")
        import psycopg  # type: ignore
        return psycopg.connect(self._dsn)


class RedisIntegration:
    """Redis via redis-py. ``pip install redis`` + a URL."""

    name = "redis"

    def __init__(self, url: str = "",
                 config: IntegrationConfig | None = None) -> None:
        self._url = url
        self.config = config or IntegrationConfig()

    def configured(self) -> bool:
        return bool(self._url) and _installed("redis")

    def health(self) -> IntegrationHealth:
        if not _installed("redis"):
            return IntegrationHealth(self.name, False, None,
                                     "redis not installed (pip install redis)")
        if not self._url:
            return IntegrationHealth(self.name, False, None, "no URL configured")
        return IntegrationHealth(self.name, True, None,
                                 "configured; connection not opened offline")

    def client(self) -> Any:
        if not _installed("redis"):
            raise IntegrationError("redis not installed — `pip install redis`")
        if not self._url:
            raise IntegrationError("Redis URL not configured")
        import redis  # type: ignore
        return redis.from_url(self._url)


# The catalogue of adapters shipped in this representative set.
KNOWN_ADAPTERS = {
    "github": GitHubIntegration,
    "slack": SlackIntegration,
    "postgres": PostgresIntegration,
    "redis": RedisIntegration,
}


def available_integrations() -> list[IntegrationHealth]:
    """Health of every known adapter with default (empty) configuration —
    an honest snapshot of what would work without further setup."""
    return [cls().health() for cls in KNOWN_ADAPTERS.values()]
