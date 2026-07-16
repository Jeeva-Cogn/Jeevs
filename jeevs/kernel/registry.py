"""Subsystem contract and registry.

Every subsystem the kernel manages implements :class:`Subsystem`. The
registry owns the mapping from subsystem name to instance and enforces the
canonical boot order declared in :data:`jeevs.SUBSYSTEM_BOOT_ORDER` — a
subsystem may only depend on subsystems that boot before it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable

from jeevs import SUBSYSTEM_BOOT_ORDER


class HealthStatus(StrEnum):
    HEALTHY = "healthy"
    DEGRADED = "degraded"   # functional but impaired; kernel keeps running
    UNHEALTHY = "unhealthy"  # kernel marks the OS degraded and blocks new work


@dataclass(frozen=True, slots=True)
class HealthReport:
    status: HealthStatus
    detail: str = ""


@runtime_checkable
class Subsystem(Protocol):
    """Lifecycle contract every managed subsystem implements.

    ``name`` must match an entry in :data:`jeevs.SUBSYSTEM_BOOT_ORDER`.
    ``start`` may assume every earlier subsystem is already running;
    ``stop`` must be idempotent and tolerate a partially started state,
    because shutdown also runs after failed boots.
    """

    @property
    def name(self) -> str: ...

    async def start(self) -> None: ...

    async def stop(self) -> None: ...

    def health(self) -> HealthReport: ...


class UnknownSubsystemError(KeyError):
    """A subsystem name not present in the canonical boot order."""


class SubsystemRegistry:
    """Holds subsystem instances and yields them in boot/shutdown order."""

    def __init__(self) -> None:
        self._subsystems: dict[str, Subsystem] = {}

    def register(self, subsystem: Subsystem) -> None:
        if subsystem.name not in SUBSYSTEM_BOOT_ORDER:
            raise UnknownSubsystemError(
                f"{subsystem.name!r} is not in SUBSYSTEM_BOOT_ORDER; "
                "new subsystems are an architecture change, not a runtime one"
            )
        if subsystem.name in self._subsystems:
            raise ValueError(f"subsystem {subsystem.name!r} registered twice")
        self._subsystems[subsystem.name] = subsystem

    def get(self, name: str) -> Subsystem:
        return self._subsystems[name]

    def boot_sequence(self) -> list[Subsystem]:
        """Registered subsystems in canonical boot order."""
        return [
            self._subsystems[name]
            for name in SUBSYSTEM_BOOT_ORDER
            if name in self._subsystems
        ]

    def shutdown_sequence(self) -> list[Subsystem]:
        """Reverse boot order: dependents stop before their dependencies."""
        return list(reversed(self.boot_sequence()))

    def health_snapshot(self) -> dict[str, HealthReport]:
        return {name: subsystem.health() for name, subsystem in self._subsystems.items()}
