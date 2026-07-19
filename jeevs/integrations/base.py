"""The integration contract — one shape for every external tool.

Every integration (source control, chat, databases, cloud, browsers, …)
implements the same small contract so Prime can treat them uniformly:
configuration, an honest health/reachability report, and — through
:func:`resilient_call` — retries, timeouts, and telemetry for free (composing
the frozen hardening guards). Adapters are honest about their state: an
integration with no credentials reports ``configured=False``; one whose SDK is
missing raises an actionable :class:`IntegrationError`. Nothing pretends to be
connected when it is not.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol, TypeVar, runtime_checkable

from jeevs.hardening import RetriesExhausted, TimeoutExceeded, retry_async, with_timeout

T = TypeVar("T")

# The uniform capability vocabulary every integration advertises support for.
CAPABILITIES = (
    "auth", "permissions", "retries", "health", "timeouts", "telemetry",
    "streaming", "error_recovery", "configuration",
)


class IntegrationError(RuntimeError):
    """An integration is unconfigured, its SDK is missing, or a call failed."""


@dataclass(frozen=True, slots=True)
class IntegrationConfig:
    timeout_seconds: float = 15.0
    retries: int = 3
    backoff_seconds: float = 0.0        # 0 = no sleep (tests); >0 in production


@dataclass(frozen=True, slots=True)
class IntegrationHealth:
    name: str
    configured: bool
    reachable: bool | None              # None = not checked (no network here)
    detail: str

    def as_dict(self) -> dict[str, Any]:
        return {"name": self.name, "configured": self.configured,
                "reachable": self.reachable, "detail": self.detail}


@runtime_checkable
class Integration(Protocol):
    name: str

    def configured(self) -> bool:
        """Whether the integration has what it needs to operate."""

    def health(self) -> IntegrationHealth:
        """An honest health report (reachability may be unknown)."""


@dataclass(frozen=True, slots=True)
class BaseIntegration:
    """Shared config + capability advertisement for concrete adapters."""

    name: str = "integration"
    config: IntegrationConfig = field(default_factory=IntegrationConfig)

    def capabilities(self) -> tuple[str, ...]:
        return CAPABILITIES


async def resilient_call(fn: Callable[[], Awaitable[T]], *,
                         config: IntegrationConfig | None = None,
                         telemetry: Any | None = None,
                         operation: str = "") -> T:
    """Run an integration call with retries, a timeout, and telemetry.

    Composes the frozen hardening guards. On exhausted retries or timeout it
    raises :class:`IntegrationError` (never swallows the failure). If a
    telemetry collector is supplied, latency is recorded."""
    cfg = config or IntegrationConfig()
    import time
    start = time.perf_counter()
    try:
        async def attempt() -> T:
            return await with_timeout(fn(), cfg.timeout_seconds)

        result = await retry_async(attempt, attempts=cfg.retries,
                                   base_delay=cfg.backoff_seconds,
                                   retry_on=(TimeoutExceeded, IntegrationError,
                                             ConnectionError))
        return result
    except (RetriesExhausted, TimeoutExceeded) as exc:
        raise IntegrationError(f"{operation or 'call'} failed: {exc}") from exc
    finally:
        if telemetry is not None:
            telemetry.record_latency(time.perf_counter() - start,
                                     operation=operation or "integration")
