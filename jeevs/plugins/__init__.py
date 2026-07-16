"""Plugin system — manifest-driven capability extensions.

Public contract: :class:`PluginManifest`, :class:`PluginState`,
:class:`PluginRecord`, the :data:`Capability` set, :class:`PluginError`.
See ``docs/subsystems/plugin-system.md`` for the full design.
"""

from jeevs.plugins.system import (
    Capability,
    PluginError,
    PluginManifest,
    PluginRecord,
    PluginState,
)

__all__ = [
    "Capability",
    "PluginError",
    "PluginManifest",
    "PluginRecord",
    "PluginState",
]
