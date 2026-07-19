"""Typed extension points — what kind of thing a plugin contributes.

The plugin runtime already owns discovery, manifests, capability
permissioning, health, and hot load/unload. This module adds the missing
platform vocabulary on top of it: an :class:`ExtensionKind` for every way
external code extends Jeevs, and an :class:`ExtensionHub` that validates a
contribution against its kind's integration seam before it goes live.

The kinds and their seams (each already exists in the platform; the hub
adds no new execution paths):

==================  =====================================================
Kind                Integration seam
==================  =====================================================
SPECIALIST          ``jeevs.organization.ImplementationRegistry``
SKILL               ``jeevs.skills.SkillLibrary``
KNOWLEDGE_PROVIDER  documents into ``jeevs.knowledge.KnowledgeService``
CONTEXT_PROVIDER    ``jeevs.context.ContextSource`` on the assembler
TOOL_ADAPTER        ``jeevs.tools.ToolRegistry``
REVIEWER            ``jeevs.delivery.ReviewRunner`` on a review board
TEMPLATE            ``jeevs.ecosystem`` scaffold templates
GENERATOR           a ``CognitionProvider``-shaped generator
VALIDATOR           a verification-registry verifier
==================  =====================================================

Validation performed at registration: semantic version, declared
permissions ⊆ the hub's granted set, dependencies resolve to already-loaded
extensions, platform compatibility range, non-empty documentation, and a
kind-specific duck-type check of the contributed object. Hot unload runs
the extension's detach callable and removes it — the same discipline the
plugin runtime applies to capabilities.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

PLATFORM_VERSION = "1.0"

_SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
_COMPAT = re.compile(r"^\d+\.\d+$")


class ExtensionKind(StrEnum):
    SPECIALIST = "specialist"
    SKILL = "skill"
    KNOWLEDGE_PROVIDER = "knowledge-provider"
    CONTEXT_PROVIDER = "context-provider"
    TOOL_ADAPTER = "tool-adapter"
    REVIEWER = "reviewer"
    TEMPLATE = "template"
    GENERATOR = "generator"
    VALIDATOR = "validator"


# Duck-type contract per kind: attributes the contribution must expose.
_KIND_CONTRACTS: dict[ExtensionKind, tuple[str, ...]] = {
    ExtensionKind.SPECIALIST: ("execute",),          # StepExecutor
    ExtensionKind.SKILL: ("skill_id", "sections"),   # skill package shape
    ExtensionKind.KNOWLEDGE_PROVIDER: ("ingest_into",),
    ExtensionKind.CONTEXT_PROVIDER: ("name", "collect"),
    ExtensionKind.TOOL_ADAPTER: ("name", "invoke", "capabilities"),
    ExtensionKind.REVIEWER: ("kind", "run"),         # ReviewRunner
    ExtensionKind.TEMPLATE: ("template_id", "render"),
    ExtensionKind.GENERATOR: ("generate",),          # CognitionProvider
    ExtensionKind.VALIDATOR: ("name", "can_verify", "verify"),
}


class ExtensionError(RuntimeError):
    """A contribution failed validation; the message names every problem."""


@dataclass(frozen=True, slots=True)
class ExtensionManifest:
    """What an external contribution declares about itself."""

    extension_id: str
    kind: ExtensionKind
    version: str                          # semver
    description: str                      # required documentation
    permissions: tuple[str, ...] = ()
    dependencies: tuple[str, ...] = ()    # other extension ids
    compatible_with: str = PLATFORM_VERSION  # platform major.minor
    documentation: str = ""               # usage docs (required)


@dataclass(slots=True)
class LoadedExtension:
    manifest: ExtensionManifest
    contribution: Any
    detach: Callable[[], None] | None = None
    loaded: bool = True


class ExtensionHub:
    """Validated registration and hot lifecycle for typed contributions."""

    def __init__(self, *, granted_permissions: frozenset[str] = frozenset(),
                 platform_version: str = PLATFORM_VERSION) -> None:
        self._granted = granted_permissions
        self._platform = platform_version
        self._extensions: dict[str, LoadedExtension] = {}

    # -- registration ---------------------------------------------------------

    def load(self, manifest: ExtensionManifest, contribution: Any,
             *, detach: Callable[[], None] | None = None) -> LoadedExtension:
        problems = self._validate(manifest, contribution)
        if problems:
            raise ExtensionError(
                f"extension {manifest.extension_id!r} failed validation: "
                + "; ".join(problems)
            )
        loaded = LoadedExtension(manifest=manifest, contribution=contribution,
                                 detach=detach)
        self._extensions[manifest.extension_id] = loaded
        return loaded

    def unload(self, extension_id: str) -> None:
        """Hot unload: run the detach callable, then forget the extension.
        Extensions others depend on refuse to unload — dependents first."""
        loaded = self._get(extension_id)
        dependents = [
            e.manifest.extension_id for e in self._extensions.values()
            if extension_id in e.manifest.dependencies and e.loaded
        ]
        if dependents:
            raise ExtensionError(
                f"cannot unload {extension_id!r}: depended on by "
                + ", ".join(sorted(dependents))
            )
        if loaded.detach is not None:
            loaded.detach()
        loaded.loaded = False
        del self._extensions[extension_id]

    # -- introspection --------------------------------------------------------

    def get(self, extension_id: str) -> Any:
        return self._get(extension_id).contribution

    def by_kind(self, kind: ExtensionKind) -> tuple[LoadedExtension, ...]:
        return tuple(
            e for e in self._extensions.values() if e.manifest.kind is kind
        )

    def catalog(self) -> tuple[dict[str, Any], ...]:
        return tuple(
            {"extension_id": e.manifest.extension_id,
             "kind": e.manifest.kind.value,
             "version": e.manifest.version,
             "permissions": list(e.manifest.permissions),
             "dependencies": list(e.manifest.dependencies),
             "description": e.manifest.description}
            for e in sorted(self._extensions.values(),
                            key=lambda e: e.manifest.extension_id)
        )

    # -- internals ------------------------------------------------------------

    def _get(self, extension_id: str) -> LoadedExtension:
        try:
            return self._extensions[extension_id]
        except KeyError:
            raise ExtensionError(
                f"unknown extension {extension_id!r}"
            ) from None

    def _validate(self, manifest: ExtensionManifest,
                  contribution: Any) -> list[str]:
        problems: list[str] = []
        if manifest.extension_id in self._extensions:
            problems.append("an extension with this id is already loaded")
        if not _SEMVER.match(manifest.version):
            problems.append(f"version {manifest.version!r} is not semver")
        if not _COMPAT.match(manifest.compatible_with):
            problems.append(
                f"compatible_with {manifest.compatible_with!r} is not "
                "major.minor"
            )
        elif manifest.compatible_with.split(".")[0] != \
                self._platform.split(".")[0]:
            problems.append(
                f"built for platform {manifest.compatible_with}, this "
                f"platform is {self._platform} — major versions differ"
            )
        undeclared = sorted(set(manifest.permissions) - self._granted)
        if undeclared:
            problems.append(
                f"permissions not granted by this hub: {undeclared}"
            )
        missing_deps = sorted(
            d for d in manifest.dependencies if d not in self._extensions
        )
        if missing_deps:
            problems.append(f"unresolved dependencies: {missing_deps}")
        if not manifest.description.strip() or not manifest.documentation.strip():
            problems.append(
                "description and documentation are both required — an "
                "undocumented extension is unreviewable"
            )
        contract = _KIND_CONTRACTS[manifest.kind]
        missing_attrs = sorted(
            a for a in contract if not hasattr(contribution, a)
        )
        if missing_attrs:
            problems.append(
                f"contribution does not satisfy the {manifest.kind.value} "
                f"contract; missing: {missing_attrs}"
            )
        return problems
