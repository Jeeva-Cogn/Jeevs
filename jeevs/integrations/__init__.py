"""External tool integrations — one honest contract for every adapter.

Real clients that work with real credentials and report honestly when they are
unconfigured or their SDK is missing. Every adapter advertises the same
capabilities (auth, permissions, retries, health, timeouts, telemetry,
streaming, error recovery, configuration) and gets retries/timeouts/telemetry
for free through :func:`resilient_call`, which composes the frozen hardening
guards. See ``docs/enterprise/integrations.md``.
"""

from jeevs.integrations.adapters import (
    KNOWN_ADAPTERS,
    GitHubIntegration,
    PostgresIntegration,
    RedisIntegration,
    SlackIntegration,
    available_integrations,
)
from jeevs.integrations.base import (
    CAPABILITIES,
    BaseIntegration,
    Integration,
    IntegrationConfig,
    IntegrationError,
    IntegrationHealth,
    resilient_call,
)

__all__ = [
    "CAPABILITIES",
    "KNOWN_ADAPTERS",
    "BaseIntegration",
    "GitHubIntegration",
    "Integration",
    "IntegrationConfig",
    "IntegrationError",
    "IntegrationHealth",
    "PostgresIntegration",
    "RedisIntegration",
    "SlackIntegration",
    "available_integrations",
    "resilient_call",
]
