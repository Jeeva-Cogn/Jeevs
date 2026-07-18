"""The official plugin registry — multi-version indexing over the marketplace.

Composes the Phase 5G marketplace (packages, Ed25519 signatures, semver
constraints, dependency resolution, OS-compatibility) into a registry that
holds *many versions* of each plugin and answers the questions a package
manager needs: what versions exist, which is the latest that satisfies a
constraint, and which is the latest compatible with a given OS version. It
adds indexing and selection; it does not reimplement trust or resolution.
"""

from __future__ import annotations

from dataclasses import dataclass

from jeevs.autonomy.marketplace import (
    DependencyResolver,
    PluginPackage,
    ResolutionResult,
    SemVer,
    compatible_with,
    satisfies,
)


class EcosystemError(ValueError):
    """Registry indexing or selection failure."""


def _version_key(version: str) -> tuple[int, int, int]:
    v = SemVer.parse(version)
    return (v.major, v.minor, v.patch)


@dataclass(frozen=True, slots=True)
class PublishedVersion:
    plugin_id: str
    version: str
    package: PluginPackage


class EcosystemRegistry:
    """An index of published plugin versions."""

    def __init__(self, *, os_version: str = "0.1") -> None:
        self._os_version = os_version
        # plugin_id -> {version -> package}
        self._index: dict[str, dict[str, PluginPackage]] = {}

    def publish(self, package: PluginPackage) -> PublishedVersion:
        versions = self._index.setdefault(package.plugin_id, {})
        if package.version in versions:
            raise EcosystemError(
                f"{package.plugin_id} {package.version} already published")
        # Validate the version string up front.
        _version_key(package.version)
        versions[package.version] = package
        return PublishedVersion(package.plugin_id, package.version, package)

    def plugin_ids(self) -> list[str]:
        return sorted(self._index)

    def versions(self, plugin_id: str) -> list[str]:
        """All published versions of a plugin, newest first."""
        versions = self._index.get(plugin_id, {})
        return sorted(versions, key=_version_key, reverse=True)

    def get(self, plugin_id: str, version: str) -> PluginPackage | None:
        return self._index.get(plugin_id, {}).get(version)

    def latest(self, plugin_id: str) -> PluginPackage | None:
        versions = self.versions(plugin_id)
        if not versions:
            return None
        return self._index[plugin_id][versions[0]]

    def find(self, plugin_id: str, constraint: str) -> PluginPackage | None:
        """The newest published version satisfying a semver constraint."""
        for version in self.versions(plugin_id):
            if satisfies(version, constraint):
                return self._index[plugin_id][version]
        return None

    def latest_compatible(self, plugin_id: str) -> PluginPackage | None:
        """The newest version compatible with the registry's OS version."""
        for version in self.versions(plugin_id):
            package = self._index[plugin_id][version]
            if compatible_with(package.manifest.requires_jeevs, self._os_version):
                return package
        return None

    def resolve_latest(self) -> ResolutionResult:
        """Dependency-resolve the latest version of every plugin together."""
        latest = [self.latest(pid) for pid in self.plugin_ids()]
        packages = [p for p in latest if p is not None]
        return DependencyResolver(packages).resolve()
