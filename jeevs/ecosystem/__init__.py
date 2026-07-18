"""The Jeevs ecosystem — plugin scaffolding, packaging, and the registry.

Composes the Phase 5G marketplace (signatures, semver, dependency resolution,
compatibility) into the developer-facing ecosystem surface:

- :mod:`.templates` — scaffold a valid plugin skeleton in one call.
- :mod:`.registry` — the official registry: multi-version indexing, latest /
  constraint / compatibility selection, and dependency resolution.

Trust, signatures, and resolution remain the marketplace's job; this layer
adds authoring and indexing on top.
"""

from jeevs.ecosystem.registry import (
    EcosystemError,
    EcosystemRegistry,
    PublishedVersion,
)
from jeevs.ecosystem.templates import scaffold_plugin, write_scaffold

__all__ = [
    "EcosystemError",
    "EcosystemRegistry",
    "PublishedVersion",
    "scaffold_plugin",
    "write_scaffold",
]
