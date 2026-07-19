"""The tool contract: capabilities, permissions, auth, health, logging,
retry, timeouts — one wrapper, every tool.

A tool is a named set of **operations** (async callables returning
:class:`~jeevs.plugins.ProviderResult`). The adapter owns everything around
the call so no operation implementation re-implements discipline:

- **permissions**: every operation declares the permission it needs; the
  adapter refuses calls whose permission was not granted at construction.
- **authentication**: an :class:`AuthState` callable reports whether the
  tool's credentials/transport are present; unauthenticated tools fail
  closed with :class:`ToolUnconfiguredError` and report it in health.
- **health**: real call/failure/latency counters per tool.
- **logging**: every call emits a ``tool.call`` event on the bus (when one
  is attached) with tool, operation, outcome, and latency.
- **retry**: bounded attempts with exponential backoff for retryable
  failures (the operation raising, or ``ProviderResult.ok`` False when the
  operation is marked retryable).
- **timeouts**: every attempt runs under ``asyncio.timeout``.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from jeevs.events import Event, EventBus, EventCategory
from jeevs.plugins import ProviderResult

Operation = Callable[..., Awaitable[ProviderResult]]
AuthState = Callable[[], bool]


class ToolError(RuntimeError):
    """Base for tool-framework failures."""


class ToolPermissionError(ToolError):
    """The operation's required permission was not granted."""


class ToolUnconfiguredError(ToolError):
    """The tool's transport/credentials are absent; it fails closed."""


class ToolSelectionError(ToolError):
    """No registered, permitted, configured tool covers the capability."""


@dataclass(frozen=True, slots=True)
class ToolCall:
    """One operation of a tool: what it does and what it requires."""

    name: str                    # operation name, e.g. "open_pull_request"
    capability: str              # what it provides, e.g. "vcs.pull_request"
    permission: str              # required grant, e.g. "vcs:write"
    handler: Operation
    retryable: bool = False
    max_attempts: int = 1        # total attempts (retryable only)
    timeout_seconds: float = 60.0


@dataclass(slots=True)
class ToolHealth:
    tool: str
    configured: bool
    calls: int = 0
    failures: int = 0
    retries: int = 0
    total_latency_ms: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool, "configured": self.configured,
            "calls": self.calls, "failures": self.failures,
            "retries": self.retries,
            "avg_latency_ms": round(
                self.total_latency_ms / self.calls, 2) if self.calls else 0.0,
        }


class ToolAdapter:
    """One tool behind the uniform contract."""

    def __init__(
        self,
        name: str,
        operations: tuple[ToolCall, ...],
        *,
        granted_permissions: frozenset[str] = frozenset(),
        auth: AuthState | None = None,
        bus: EventBus | None = None,
        backoff_base_seconds: float = 0.05,
        description: str = "",
    ) -> None:
        if not operations:
            raise ToolError(f"tool {name!r} declares no operations")
        names = [op.name for op in operations]
        if len(names) != len(set(names)):
            raise ToolError(f"tool {name!r} has duplicate operation names")
        self.name = name
        self.description = description
        self._operations = {op.name: op for op in operations}
        self._granted = granted_permissions
        self._auth = auth or (lambda: True)
        self._bus = bus
        self._backoff = backoff_base_seconds
        self.health = ToolHealth(tool=name, configured=self.configured)

    # -- introspection --------------------------------------------------------

    @property
    def configured(self) -> bool:
        return bool(self._auth())

    def capabilities(self) -> tuple[str, ...]:
        return tuple(sorted({op.capability for op in self._operations.values()}))

    def operations(self) -> tuple[str, ...]:
        return tuple(sorted(self._operations))

    def required_permissions(self) -> tuple[str, ...]:
        return tuple(sorted({op.permission for op in self._operations.values()}))

    def permitted(self, operation: str) -> bool:
        op = self._operations.get(operation)
        return op is not None and op.permission in self._granted

    # -- invocation -----------------------------------------------------------

    async def invoke(self, operation: str, /, **kwargs: Any) -> ProviderResult:
        try:
            op = self._operations[operation]
        except KeyError:
            raise ToolError(
                f"tool {self.name!r} has no operation {operation!r}; "
                f"available: {', '.join(self.operations())}"
            ) from None
        if op.permission not in self._granted:
            raise ToolPermissionError(
                f"{self.name}.{operation} requires permission "
                f"{op.permission!r}, which was not granted"
            )
        if not self.configured:
            self.health.configured = False
            raise ToolUnconfiguredError(
                f"tool {self.name!r} is not configured (missing credentials "
                "or transport); refusing to pretend"
            )

        attempts = max(1, op.max_attempts if op.retryable else 1)
        last_error: str = ""
        for attempt in range(1, attempts + 1):
            started = time.monotonic()
            self.health.calls += 1
            try:
                async with asyncio.timeout(op.timeout_seconds):
                    result = await op.handler(**kwargs)
            except TimeoutError:
                result = ProviderResult(
                    ok=False, action=f"{self.name}.{operation}",
                    summary=f"timed out after {op.timeout_seconds}s",
                )
            except ToolError:
                raise
            except Exception as exc:
                result = ProviderResult(
                    ok=False, action=f"{self.name}.{operation}",
                    summary=f"raised {type(exc).__name__}: {exc}",
                )
            latency_ms = (time.monotonic() - started) * 1000
            self.health.total_latency_ms += latency_ms
            if not result.ok:
                self.health.failures += 1
                last_error = result.summary
            await self._log(operation, result.ok, latency_ms, attempt)
            if result.ok or attempt == attempts:
                return result
            self.health.retries += 1
            await asyncio.sleep(self._backoff * (2 ** (attempt - 1)))
        # Unreachable: the loop always returns on the final attempt.
        raise ToolError(f"{self.name}.{operation} failed: {last_error}")

    async def _log(self, operation: str, ok: bool, latency_ms: float,
                   attempt: int) -> None:
        if self._bus is None:
            return
        await self._bus.publish(Event(
            "tool.call", EventCategory.EXTENSION,
            {"tool": self.name, "operation": operation, "ok": ok,
             "latency_ms": round(latency_ms, 2), "attempt": attempt},
            source=f"tool:{self.name}",
        ))


class ToolRegistry:
    """Registration and automatic selection by capability."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolAdapter] = {}

    def register(self, adapter: ToolAdapter) -> None:
        if adapter.name in self._tools:
            raise ToolError(f"tool {adapter.name!r} already registered")
        self._tools[adapter.name] = adapter

    def get(self, name: str) -> ToolAdapter:
        try:
            return self._tools[name]
        except KeyError:
            raise ToolError(f"unknown tool {name!r}") from None

    def tools(self) -> tuple[ToolAdapter, ...]:
        return tuple(self._tools[n] for n in sorted(self._tools))

    def select(self, capability: str) -> ToolAdapter:
        """The tool for a capability: configured candidates first, ties
        broken by observed reliability (fewest failures per call)."""
        candidates = [
            t for t in self._tools.values() if capability in t.capabilities()
        ]
        if not candidates:
            raise ToolSelectionError(
                f"no registered tool provides capability {capability!r}"
            )
        configured = [t for t in candidates if t.configured]
        if not configured:
            names = ", ".join(sorted(t.name for t in candidates))
            raise ToolSelectionError(
                f"capability {capability!r} is provided only by unconfigured "
                f"tool(s): {names} — supply their credentials/transports"
            )

        def reliability(tool: ToolAdapter) -> float:
            if tool.health.calls == 0:
                return 0.0
            return tool.health.failures / tool.health.calls

        return min(configured, key=lambda t: (reliability(t), t.name))

    async def invoke(self, capability: str, operation: str, /,
                     **kwargs: Any) -> ProviderResult:
        """Auto-select by capability, then invoke."""
        return await self.select(capability).invoke(operation, **kwargs)

    def capability_matrix(self) -> dict[str, tuple[str, ...]]:
        matrix: dict[str, list[str]] = {}
        for tool in self._tools.values():
            for capability in tool.capabilities():
                matrix.setdefault(capability, []).append(tool.name)
        return {c: tuple(sorted(ts)) for c, ts in sorted(matrix.items())}

    def health_report(self) -> tuple[dict[str, Any], ...]:
        return tuple(t.health.as_dict() for t in self.tools())


# Convenience: build a grant set for adapter construction.
def grant(*permissions: str) -> frozenset[str]:
    return frozenset(permissions)
