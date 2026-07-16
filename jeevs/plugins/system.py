"""Plugin system — packaged capability extensions.

Plugins extend what the OS can *do* without changing what the OS *is*: a
plugin may register hooks, subscribe to events, contribute context sources,
add governance policies, register routing profiles, or expose tools. It may
never add subsystems, invent hook points, or bypass governance — every plugin
capability flows through the same contracts core code uses.

A plugin is a directory under a configured plugin root containing
``plugin.yaml`` (the manifest, validated against :class:`PluginManifest`) and
a Python package whose entry point exposes ``activate(api)`` /
``deactivate()``. The manifest declares every capability the plugin intends
to use; the :class:`PluginAPI` handed to ``activate`` only exposes the
declared capabilities, so the manifest is an enforced permission boundary,
not documentation.

Lifecycle: DISCOVERED → VALIDATED → (trusted?) ACTIVE | DISABLED → FAILED on
error. A plugin failure is contained: its hooks are detached via
``HookRegistry.detach_owner`` and its subscriptions dropped; the OS keeps
running.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PluginState(StrEnum):
    DISCOVERED = "discovered"
    VALIDATED = "validated"
    ACTIVE = "active"
    DISABLED = "disabled"   # valid but not on the trusted list
    FAILED = "failed"


# The closed set of things a plugin may request. Adding a capability kind is
# an architecture change reviewed like one.
Capability = Literal[
    "hooks",             # register at existing HookPoints
    "events",            # subscribe/publish on the bus
    "context-source",    # contribute a ContextSource
    "governance-policy", # add policies (may only tighten, never loosen)
    "routing-profile",   # register ModelProfiles / RoutingRules
    "tools",             # expose tool implementations to workflow steps
    "knowledge",         # contribute knowledge documents
    "metrics",           # emit custom metrics
]


class PluginManifest(BaseModel):
    """Schema of ``plugin.yaml``. ``extra="forbid"`` makes unknown manifest

    keys a validation failure — a plugin cannot smuggle undeclared intent."""

    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^[a-z][a-z0-9-]{2,63}$")
    name: str
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    description: str
    entry_point: str = Field(
        description="Import path of the module exposing activate()/deactivate()"
    )
    capabilities: list[Capability] = Field(min_length=1)
    # Minimum OS version this plugin was built against (semver major.minor).
    requires_jeevs: str = Field(default="0.1", pattern=r"^\d+\.\d+$")
    python_dependencies: list[str] = Field(default_factory=list)


class PluginError(RuntimeError):
    """Raised for manifest validation, activation, or capability violations."""


class PluginRecord(BaseModel):
    """Registry entry tracking one discovered plugin through its lifecycle."""

    manifest: PluginManifest
    state: PluginState
    path: str                       # directory the plugin was discovered in
    error: str = ""                 # populated when state is FAILED
