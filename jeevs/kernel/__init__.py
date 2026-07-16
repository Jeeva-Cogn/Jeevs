"""Kernel — boot lifecycle, subsystem registry, and health.

Public contract: :class:`Kernel`, :class:`KernelState`, the
:class:`Subsystem` protocol, and :class:`SubsystemRegistry`.
See ``docs/architecture/runtime.md`` for the full design.
"""

from jeevs.kernel.lifecycle import Kernel, KernelState
from jeevs.kernel.registry import (
    HealthReport,
    HealthStatus,
    Subsystem,
    SubsystemRegistry,
    UnknownSubsystemError,
)

__all__ = [
    "HealthReport",
    "HealthStatus",
    "Kernel",
    "KernelState",
    "Subsystem",
    "SubsystemRegistry",
    "UnknownSubsystemError",
]
