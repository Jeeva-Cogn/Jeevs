"""Kernel boot and shutdown orchestration.

The kernel is deliberately thin: it loads configuration, creates the two
communication primitives every subsystem shares (event bus, hook registry),
brings subsystems up in canonical order, and tears them down in reverse.
All domain behavior lives in the subsystems; the kernel only sequences them.

Boot is fail-fast: if any subsystem's ``start`` raises, the kernel emits
``kernel.subsystem.failed``, stops every subsystem already started (in
reverse order), and re-raises. A partially booted OS never accepts work.
"""

from __future__ import annotations

import logging
from enum import StrEnum
from pathlib import Path

from jeevs.config import JeevsConfig, load_config
from jeevs.events import CoreEvents, Event, EventBus, EventCategory
from jeevs.hooks import HookRegistry
from jeevs.kernel.registry import Subsystem, SubsystemRegistry

logger = logging.getLogger("jeevs.kernel")


class KernelState(StrEnum):
    CREATED = "created"
    BOOTING = "booting"
    RUNNING = "running"
    STOPPING = "stopping"
    STOPPED = "stopped"
    FAILED = "failed"


class Kernel:
    """Owns the process lifecycle of a Jeevs OS instance."""

    def __init__(self, config: JeevsConfig | None = None) -> None:
        self.config = config or load_config()
        self.events = EventBus()
        self.hooks = HookRegistry()
        self.registry = SubsystemRegistry()
        self.state = KernelState.CREATED

    def register(self, subsystem: Subsystem) -> None:
        """Register a subsystem before boot. Registration after boot is an

        error: the running set of subsystems is fixed for the process
        lifetime (plugins extend behavior *within* subsystems instead)."""
        if self.state is not KernelState.CREATED:
            raise RuntimeError("subsystems must be registered before boot")
        self.registry.register(subsystem)

    async def boot(self) -> None:
        if self.state is not KernelState.CREATED:
            raise RuntimeError(f"cannot boot from state {self.state}")
        self.state = KernelState.BOOTING
        self._ensure_state_dir()
        await self.events.publish(
            Event(CoreEvents.KERNEL_BOOT_STARTED, EventCategory.LIFECYCLE)
        )

        started: list[Subsystem] = []
        current = "unknown"
        try:
            for subsystem in self.registry.boot_sequence():
                current = subsystem.name
                await subsystem.start()
                started.append(subsystem)
                await self.events.publish(
                    Event(
                        CoreEvents.SUBSYSTEM_STARTED,
                        EventCategory.LIFECYCLE,
                        {"subsystem": subsystem.name},
                    )
                )
        except Exception as exc:
            self.state = KernelState.FAILED
            logger.exception("boot failed while starting %s", current)
            await self.events.publish(
                Event(
                    CoreEvents.SUBSYSTEM_FAILED,
                    EventCategory.LIFECYCLE,
                    {"subsystem": current, "error": str(exc)},
                )
            )
            for running in reversed(started):
                await self._safe_stop(running)
            raise

        self.state = KernelState.RUNNING
        await self.events.publish(
            Event(CoreEvents.KERNEL_BOOT_COMPLETED, EventCategory.LIFECYCLE)
        )

    async def shutdown(self) -> None:
        if self.state not in (KernelState.RUNNING, KernelState.FAILED):
            return
        self.state = KernelState.STOPPING
        await self.events.publish(
            Event(CoreEvents.KERNEL_SHUTDOWN_STARTED, EventCategory.LIFECYCLE)
        )
        for subsystem in self.registry.shutdown_sequence():
            await self._safe_stop(subsystem)
        self.state = KernelState.STOPPED

    def _ensure_state_dir(self) -> None:
        state_dir: Path = self.config.kernel.state_dir
        for child in ("memory", "events", "metrics", "logs"):
            (state_dir / child).mkdir(parents=True, exist_ok=True)

    @staticmethod
    async def _safe_stop(subsystem: Subsystem) -> None:
        try:
            await subsystem.stop()
        except Exception:
            logger.exception("error stopping subsystem %s", subsystem.name)
