"""Plugin runtime — governed, permissioned, health-instrumented capabilities.

The runtime hosts the organization's fifteen capability plugins and answers
one question for Prime's workforce: *give me this specialist's kit*. Every
call through a runtime kit:

1. passes the fail-closed ``PRE_TOOL_USE`` hook chain (governance sees the
   actor, plugin, and method — a blocked call never reaches the backend);
2. is permission-checked against the organization's plugin matrix (the
   permission registry *is* the org's data — one source of truth);
3. is timed and recorded in the health tracker, success or failure.

Plugins expose capabilities; they never orchestrate, never see Prime, and
never reach other plugins except through declared dependencies. Isolation
failures are contained: a raising plugin call returns a failed ToolRun and
a health observation — never a crashed specialist process.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from jeevs.agents.capabilities import CAPABILITY_INTERFACES, CapabilityKit, ToolRun
from jeevs.hooks import HookPoint, HookRegistry
from jeevs.organization import PLANNED_PLUGINS, OrganizationRegistry
from jeevs.plugins.health import CallTimer, HealthTracker
from jeevs.verification import EvidenceKind


class PluginRuntimeError(ValueError):
    """Registration or validation failed; carries every problem found."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        joined = "\n  - ".join(problems)
        super().__init__(f"plugin runtime validation failed:\n  - {joined}")


@dataclass(frozen=True, slots=True)
class PluginRegistration:
    """One hosted capability plugin."""

    plugin_id: str                       # ∈ PLANNED_PLUGINS
    version: str                         # semver
    implementation: object               # satisfies the capability interface
    provides: tuple[str, ...] = ()       # capability method names exposed
    requires: tuple[str, ...] = ()       # other plugin ids it depends on
    compatible_jeevs: str = ">=0.1"      # OS compatibility declaration
    available: bool = True               # False: registered, known-unusable


class _GovernedCapability:
    """The per-specialist proxy around one plugin implementation."""

    def __init__(self, registration: PluginRegistration, actor: str,
                 hooks: HookRegistry, health: HealthTracker) -> None:
        self._registration = registration
        self._actor = actor
        self._hooks = hooks
        self._health = health

    def __getattr__(self, method: str) -> Any:
        target = getattr(self._registration.implementation, method)

        async def governed(*args: Any, **kwargs: Any) -> ToolRun:
            plugin_id = self._registration.plugin_id
            chain = await self._hooks.run(HookPoint.PRE_TOOL_USE, {
                "actor": self._actor,
                "plugin": plugin_id,
                "method": method,
                "arguments": [repr(a)[:200] for a in args],
            })
            if not chain.allowed:
                self._health.observe(plugin_id, ok=False, latency_ms=0.0,
                                     error=f"governance blocked: {chain.reason}")
                return ToolRun(
                    ok=False,
                    command=f"{plugin_id}.{method}",
                    summary=f"blocked by {chain.blocked_by}: {chain.reason}",
                    evidence_kind=EvidenceKind.COMMAND,
                )
            timer = CallTimer()
            try:
                run: ToolRun = await target(*args, **kwargs)
            except Exception as exc:  # isolation: plugin faults are contained
                self._health.observe(plugin_id, ok=False,
                                     latency_ms=timer.elapsed_ms, error=str(exc))
                return ToolRun(
                    ok=False,
                    command=f"{plugin_id}.{method}",
                    summary=f"plugin fault: {exc}",
                    evidence_kind=EvidenceKind.COMMAND,
                )
            self._health.observe(plugin_id, ok=run.ok,
                                 latency_ms=timer.elapsed_ms,
                                 error="" if run.ok else run.summary)
            return run

        return governed


class PluginRuntime:
    """Registries (plugin, capability, dependency, version, permission,

    compatibility, health) plus governed kit construction."""

    def __init__(self, org: OrganizationRegistry, hooks: HookRegistry) -> None:
        self._org = org
        self._hooks = hooks
        self._registrations: dict[str, PluginRegistration] = {}
        self.health = HealthTracker()

    # -- registration + validation -------------------------------------------

    def register(self, registration: PluginRegistration) -> None:
        problems: list[str] = []
        if registration.plugin_id in self._registrations:
            problems.append(f"duplicate plugin {registration.plugin_id!r}")
        if registration.plugin_id not in PLANNED_PLUGINS:
            problems.append(
                f"{registration.plugin_id!r} is not a planned plugin id"
            )
        interface = CAPABILITY_INTERFACES.get(registration.plugin_id)
        if interface is not None:
            declared = {
                name for name in vars(interface).get("__annotations__", {})
            } | {
                name for name in dir(interface) if not name.startswith("_")
            }
            for method in registration.provides:
                if method not in declared:
                    problems.append(
                        f"{registration.plugin_id}: provides {method!r} which the "
                        "capability interface does not declare"
                    )
                elif not hasattr(registration.implementation, method):
                    problems.append(
                        f"{registration.plugin_id}: implementation lacks {method!r}"
                    )
        for dependency in registration.requires:
            if dependency not in self._registrations:
                problems.append(
                    f"{registration.plugin_id}: requires {dependency!r} which is "
                    "not registered (register dependencies first)"
                )
        if problems:
            raise PluginRuntimeError(problems)
        self._registrations[registration.plugin_id] = registration
        self.health.register(registration.plugin_id, registration.version,
                             available=registration.available)

    # -- registries ------------------------------------------------------------

    def plugins(self) -> tuple[PluginRegistration, ...]:
        return tuple(self._registrations[p] for p in sorted(self._registrations))

    def capability_registry(self) -> dict[str, tuple[str, ...]]:
        return {p.plugin_id: p.provides for p in self.plugins()}

    def dependency_registry(self) -> dict[str, tuple[str, ...]]:
        return {p.plugin_id: p.requires for p in self.plugins()}

    def version_registry(self) -> dict[str, str]:
        return {p.plugin_id: p.version for p in self.plugins()}

    def compatibility_registry(self) -> dict[str, str]:
        return {p.plugin_id: p.compatible_jeevs for p in self.plugins()}

    def permission_registry(self) -> dict[str, tuple[str, ...]]:
        """plugin id → specialists allowed to use it — the org's plugin

        matrix, verbatim: one source of truth, never a second table."""
        return self._org.plugin_matrix()

    # -- kits -------------------------------------------------------------------

    def kit_for(self, specialist_id: str) -> CapabilityKit:
        """The governed capability kit for one specialist: exactly its

        allowed plugins, each proxy carrying the specialist's identity as
        the governance actor."""
        spec = self._org.get(specialist_id)
        actor = f"specialist:{specialist_id}"
        implementations = {}
        for plugin_id in spec.plugins:
            registration = self._registrations.get(plugin_id)
            if registration is None or not registration.available:
                continue  # missing/unavailable → kit lacks it; construction
                          # validation reports the gap honestly
            implementations[plugin_id] = _GovernedCapability(
                registration, actor, self._hooks, self.health
            )
        return CapabilityKit(implementations)

    def coverage_problems(self) -> list[str]:
        """Which org-required plugins are missing or unavailable."""
        problems = []
        required = set(self._org.plugin_matrix())
        for plugin_id in sorted(required):
            registration = self._registrations.get(plugin_id)
            if registration is None:
                problems.append(f"required plugin {plugin_id!r} is not registered")
            elif not registration.available:
                problems.append(f"required plugin {plugin_id!r} is unavailable")
        return problems
