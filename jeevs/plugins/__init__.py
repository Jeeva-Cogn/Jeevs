"""Plugin system — manifest-driven capability extensions.

Public contract: :class:`PluginManifest`, :class:`PluginState`,
:class:`PluginRecord`, the :data:`Capability` set, :class:`PluginError`
(Phase 1, unchanged), plus the Phase 3C runtime: provider interfaces, real
local providers, the health tracker, and :class:`PluginRuntime`.
See ``docs/subsystems/plugin-system.md`` and
``docs/architecture/intelligence-and-plugins.md``.
"""

from jeevs.plugins.health import HealthTracker, PluginHealth
from jeevs.plugins.interfaces import PROVIDER_INTERFACES, ProviderResult
from jeevs.plugins.providers import (
    DockerCli,
    LocalArtifactStore,
    LocalGit,
    LocalTerminal,
    PythonToolchain,
    WorkspaceFilesystem,
)
from jeevs.plugins.runtime import (
    PluginRegistration,
    PluginRuntime,
    PluginRuntimeError,
)
from jeevs.plugins.system import (
    Capability,
    PluginError,
    PluginManifest,
    PluginRecord,
    PluginState,
)

__all__ = [
    "PROVIDER_INTERFACES",
    "Capability",
    "DockerCli",
    "HealthTracker",
    "LocalArtifactStore",
    "LocalGit",
    "LocalTerminal",
    "PluginError",
    "PluginHealth",
    "PluginManifest",
    "PluginRecord",
    "PluginRegistration",
    "PluginRuntime",
    "PluginRuntimeError",
    "PluginState",
    "ProviderResult",
    "PythonToolchain",
    "WorkspaceFilesystem",
]
