"""Fault-injection primitives for chaos testing.

Resilience claims are worthless unless the failure is real. These wrappers
inject genuine faults into the frozen contracts — a storage layer that raises
mid-operation, a provider that fails a set number of times, a handler that
crashes — so recovery paths are exercised against actual exceptions, not
mocks that return a tidy error object. Each wrapper implements the same
contract it wraps, so it drops into the real runtime unchanged.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from jeevs.persistence import KeyValueStore


class StorageFault(RuntimeError):
    """A deliberately injected storage failure."""


class ProviderFault(RuntimeError):
    """A deliberately injected provider failure."""


class HandlerCrash(RuntimeError):
    """A deliberately injected worker-handler crash."""


class FaultInjectingKeyValueStore:
    """Wraps a real KV store and fails operations on demand.

    ``fail_after`` lets N operations succeed, then raises on the next one;
    ``fail_writes_to`` targets a specific namespace. The wrapper is otherwise
    a faithful pass-through, so state written before a fault is durably there
    when the fault clears — exactly what a transient storage blip looks like.
    """

    def __init__(self, inner: KeyValueStore) -> None:
        self._inner = inner
        self._armed = False
        self._fail_after = 0
        self._ops = 0
        self._fail_namespace: str | None = None

    def arm(self, *, fail_after: int = 0, namespace: str | None = None) -> None:
        """Arm the fault: raise once ``fail_after`` more operations run, or on
        the first operation touching ``namespace``."""
        self._armed = True
        self._fail_after = fail_after
        self._fail_namespace = namespace
        self._ops = 0

    def clear(self) -> None:
        self._armed = False

    def _maybe_fail(self, namespace: str) -> None:
        if not self._armed:
            return
        if self._fail_namespace is not None:
            if namespace == self._fail_namespace:
                raise StorageFault(f"injected storage fault on {namespace!r}")
            return
        self._ops += 1
        if self._ops > self._fail_after:
            raise StorageFault("injected storage fault")

    async def put(self, namespace: str, key: str, value: dict[str, Any]) -> None:
        self._maybe_fail(namespace)
        await self._inner.put(namespace, key, value)

    async def get(self, namespace: str, key: str) -> dict[str, Any] | None:
        self._maybe_fail(namespace)
        return await self._inner.get(namespace, key)

    async def delete(self, namespace: str, key: str) -> bool:
        self._maybe_fail(namespace)
        return await self._inner.delete(namespace, key)

    async def keys(self, namespace: str) -> list[str]:
        self._maybe_fail(namespace)
        return await self._inner.keys(namespace)


def flaky_handler(
    fail_times: int, then: dict[str, Any] | None = None
) -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]:
    """A worker handler that crashes ``fail_times`` times, then succeeds.

    Models a task that fails transiently (a flaky dependency) before the
    retry path lets it through."""
    state = {"remaining": fail_times}

    async def handler(payload: dict[str, Any]) -> dict[str, Any]:
        if state["remaining"] > 0:
            state["remaining"] -= 1
            raise HandlerCrash(
                f"injected handler crash ({state['remaining']} left)")
        return then or {"ok": True, "payload": payload}

    return handler


def crashing_handler() -> Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]:
    """A worker handler that always crashes — models a permanently broken
    task or plugin."""

    async def handler(_payload: dict[str, Any]) -> dict[str, Any]:
        raise HandlerCrash("injected permanent handler crash")

    return handler
