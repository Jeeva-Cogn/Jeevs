"""Plugin marketplace foundation — trust, versioning, and safe gating.

The frozen plugin *system* validates ``plugin.yaml`` manifests
(:class:`jeevs.plugins.PluginManifest`, the closed :data:`Capability` set,
the :class:`PluginState` lifecycle) and the Phase 3C plugin *runtime* hosts
first-party capability plugins with dependency resolution and health. This
module adds the marketplace layer for *third-party* directory plugins — the
``plugins/`` tree reserved since Phase 1 — without touching either:

- **Package format**: ``plugins/<id>/plugin.yaml`` (the frozen manifest) +
  ``marketplace.yaml`` (author, license, tags, inter-plugin dependencies,
  signature). Reuses the frozen manifest verbatim.
- **Versioning & dependency resolution**: semver comparison and constraint
  satisfaction across packages, with a topological install order and honest
  errors for missing, cyclic, or unsatisfiable dependencies.
- **Capability permissions**: requested capabilities must fall inside the
  frozen closed set *and* a deployment's allow-list.
- **Digital signatures**: Ed25519 over the canonical package bytes, via the
  ``cryptography`` library — real crypto, never hand-rolled (SEC-7).
  Verification is against a deployment's trusted public keys.
- **Compatibility validation**: ``requires_jeevs`` against the OS version.
- **Safe loading**: every check runs before a package is deemed loadable,
  producing a :class:`LoadDecision`. The foundation *gates*; it does not
  execute untrusted plugin code — sandboxed execution is a separate concern
  and is not faked here.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from pydantic import BaseModel, ConfigDict, Field

from jeevs.plugins import PluginManifest

_CONSTRAINT = re.compile(r"^(>=|<=|==|>|<|~=)?\s*(\d+)\.(\d+)\.(\d+)$")
_OS_VERSION = re.compile(r"^(\d+)\.(\d+)$")


# -- semver ---------------------------------------------------------------------

@dataclass(frozen=True, slots=True, order=True)
class SemVer:
    major: int
    minor: int
    patch: int

    @classmethod
    def parse(cls, text: str) -> SemVer:
        parts = text.strip().split(".")
        if len(parts) != 3 or not all(p.isdigit() for p in parts):
            raise MarketplaceError(f"invalid semver {text!r}")
        return cls(int(parts[0]), int(parts[1]), int(parts[2]))

    def __str__(self) -> str:
        return f"{self.major}.{self.minor}.{self.patch}"


def satisfies(version: str, constraint: str) -> bool:
    """Whether ``version`` satisfies a constraint like ``>=1.2.0``."""
    match = _CONSTRAINT.match(constraint.strip())
    if not match:
        raise MarketplaceError(f"invalid version constraint {constraint!r}")
    op = match.group(1) or "=="
    target = SemVer(int(match.group(2)), int(match.group(3)), int(match.group(4)))
    actual = SemVer.parse(version)
    if op == "==":
        return actual == target
    if op == ">=":
        return actual >= target
    if op == "<=":
        return actual <= target
    if op == ">":
        return actual > target
    if op == "<":
        return actual < target
    # ~= : compatible release — same major.minor, patch >= target.
    return (actual.major, actual.minor) == (target.major, target.minor) \
        and actual.patch >= target.patch


# -- package format -------------------------------------------------------------

class MarketplaceMetadata(BaseModel):
    """``marketplace.yaml`` — the marketplace sidecar to the frozen manifest."""

    model_config = ConfigDict(extra="forbid")

    author: str
    license: str
    homepage: str = ""
    tags: list[str] = Field(default_factory=list)
    # Inter-plugin dependencies as "<plugin-id> <constraint>", e.g. "git-tools >=1.0.0".
    plugin_dependencies: list[str] = Field(default_factory=list)
    # Hex-encoded Ed25519 signature over the canonical package bytes.
    signature: str = ""
    # Hex-encoded public key of the signer (informational; trust is by the
    # deployment's trusted-key set, not the package's self-declared key).
    signer: str = ""


@dataclass(frozen=True, slots=True)
class PluginPackage:
    """A marketplace package: the frozen manifest plus marketplace metadata."""

    manifest: PluginManifest
    metadata: MarketplaceMetadata
    source: str = ""                    # directory path, if loaded from disk

    @property
    def plugin_id(self) -> str:
        return self.manifest.id

    @property
    def version(self) -> str:
        return self.manifest.version

    def canonical_bytes(self) -> bytes:
        """Deterministic bytes signatures are computed over: the manifest and

        the signature-free metadata, canonically JSON-encoded."""
        meta = self.metadata.model_dump()
        meta.pop("signature", None)
        meta.pop("signer", None)
        payload = {
            "manifest": self.manifest.model_dump(),
            "metadata": meta,
        }
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()

    def dependencies(self) -> list[tuple[str, str]]:
        deps = []
        for entry in self.metadata.plugin_dependencies:
            plugin_id, _, constraint = entry.partition(" ")
            deps.append((plugin_id.strip(), constraint.strip() or ">=0.0.0"))
        return deps


class MarketplaceError(ValueError):
    """Package format, resolution, or trust validation failure."""


# -- signatures (real Ed25519) --------------------------------------------------

def generate_keypair() -> tuple[str, str]:
    """A fresh Ed25519 keypair as ``(private_hex, public_hex)``."""
    private = Ed25519PrivateKey.generate()
    from cryptography.hazmat.primitives import serialization
    priv_bytes = private.private_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PrivateFormat.Raw,
        encryption_algorithm=serialization.NoEncryption())
    pub_bytes = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw)
    return priv_bytes.hex(), pub_bytes.hex()


def sign_package(package: PluginPackage, private_hex: str) -> str:
    """Sign a package's canonical bytes; returns the hex signature."""
    private = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_hex))
    return private.sign(package.canonical_bytes()).hex()


def verify_package(package: PluginPackage, public_hex: str) -> bool:
    """Verify the package's declared signature against a public key."""
    if not package.metadata.signature:
        return False
    try:
        public = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_hex))
        public.verify(bytes.fromhex(package.metadata.signature),
                      package.canonical_bytes())
    except (InvalidSignature, ValueError):
        return False
    return True


# -- loading from disk ----------------------------------------------------------

def load_package(directory: Path) -> PluginPackage:
    """Load ``<dir>/plugin.yaml`` + ``<dir>/marketplace.yaml``."""
    directory = Path(directory)
    manifest_path = directory / "plugin.yaml"
    metadata_path = directory / "marketplace.yaml"
    if not manifest_path.is_file():
        raise MarketplaceError(f"no plugin.yaml in {directory}")
    if not metadata_path.is_file():
        raise MarketplaceError(f"no marketplace.yaml in {directory}")
    manifest = PluginManifest.model_validate(
        yaml.safe_load(manifest_path.read_text(encoding="utf-8")))
    metadata = MarketplaceMetadata.model_validate(
        yaml.safe_load(metadata_path.read_text(encoding="utf-8")))
    return PluginPackage(manifest=manifest, metadata=metadata,
                         source=str(directory))


def discover_packages(root: Path) -> list[PluginPackage]:
    """Every ``<root>/<id>/`` directory that holds a valid package."""
    root = Path(root)
    packages: list[PluginPackage] = []
    if not root.is_dir():
        return packages
    for child in sorted(root.iterdir()):
        if child.is_dir() and (child / "plugin.yaml").is_file():
            packages.append(load_package(child))
    return packages


# -- dependency resolution ------------------------------------------------------

@dataclass(frozen=True, slots=True)
class ResolutionResult:
    order: tuple[str, ...]              # install order (dependencies first)
    problems: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.problems


class DependencyResolver:
    """Resolves inter-plugin dependencies with version constraints."""

    def __init__(self, packages: list[PluginPackage]) -> None:
        self._by_id: dict[str, PluginPackage] = {}
        for pkg in packages:
            if pkg.plugin_id in self._by_id:
                raise MarketplaceError(f"duplicate package {pkg.plugin_id!r}")
            self._by_id[pkg.plugin_id] = pkg

    def resolve(self) -> ResolutionResult:
        problems: list[str] = []
        # Constraint satisfaction.
        for pkg in self._by_id.values():
            for dep_id, constraint in pkg.dependencies():
                target = self._by_id.get(dep_id)
                if target is None:
                    problems.append(
                        f"{pkg.plugin_id}: missing dependency {dep_id!r}")
                elif not satisfies(target.version, constraint):
                    problems.append(
                        f"{pkg.plugin_id}: {dep_id} {target.version} does not "
                        f"satisfy {constraint!r}")
        # Topological order (Kahn's), detecting cycles.
        remaining = {pid: {d for d, _ in pkg.dependencies()
                           if d in self._by_id}
                     for pid, pkg in self._by_id.items()}
        order: list[str] = []
        while remaining:
            ready = sorted(pid for pid, deps in remaining.items() if not deps)
            if not ready:
                problems.append(
                    f"dependency cycle among {sorted(remaining)}")
                break
            for pid in ready:
                order.append(pid)
                del remaining[pid]
            for deps in remaining.values():
                deps.difference_update(ready)
        return ResolutionResult(order=tuple(order), problems=tuple(problems))


# -- compatibility & permissions ------------------------------------------------

def compatible_with(requires_jeevs: str, os_version: str) -> bool:
    """Whether an OS version satisfies a plugin's ``requires_jeevs`` floor.

    Both are ``major.minor``; the OS must be the same major and >= the
    required minor (semver compatibility within a major line)."""
    req = _OS_VERSION.match(requires_jeevs)
    have = _OS_VERSION.match(os_version)
    if not req or not have:
        raise MarketplaceError(
            f"invalid version(s): requires={requires_jeevs!r} os={os_version!r}")
    req_major, req_minor = int(req.group(1)), int(req.group(2))
    have_major, have_minor = int(have.group(1)), int(have.group(2))
    return have_major == req_major and have_minor >= req_minor


# -- safe loading decision ------------------------------------------------------

@dataclass(frozen=True, slots=True)
class LoadDecision:
    plugin_id: str
    allowed: bool
    checks: dict[str, bool] = field(default_factory=dict)
    reasons: tuple[str, ...] = ()


class Marketplace:
    """Registers packages and produces safe-loading decisions."""

    def __init__(self, *, os_version: str = "0.1") -> None:
        self._os_version = os_version
        self._packages: dict[str, PluginPackage] = {}

    def register(self, package: PluginPackage) -> None:
        if package.plugin_id in self._packages:
            raise MarketplaceError(
                f"package {package.plugin_id!r} already registered")
        self._packages[package.plugin_id] = package

    def packages(self) -> tuple[PluginPackage, ...]:
        return tuple(self._packages[p] for p in sorted(self._packages))

    def resolve(self) -> ResolutionResult:
        return DependencyResolver(list(self._packages.values())).resolve()

    def load_decision(self, plugin_id: str, *,
                      trusted_keys: list[str] | None = None,
                      allowed_capabilities: list[str] | None = None,
                      require_signature: bool = True) -> LoadDecision:
        """Every gate a package must pass to be considered loadable."""
        package = self._packages.get(plugin_id)
        if package is None:
            return LoadDecision(plugin_id, False, {},
                                (f"no package {plugin_id!r}",))
        checks: dict[str, bool] = {}
        reasons: list[str] = []

        # Compatibility.
        compatible = compatible_with(package.manifest.requires_jeevs,
                                     self._os_version)
        checks["compatible"] = compatible
        if not compatible:
            reasons.append(
                f"requires Jeevs {package.manifest.requires_jeevs}, "
                f"OS is {self._os_version}")

        # Capability permissions (frozen closed set is already enforced by the
        # manifest schema; here the deployment's allow-list narrows further).
        if allowed_capabilities is not None:
            requested = set(package.manifest.capabilities)
            denied = requested - set(allowed_capabilities)
            checks["capabilities_permitted"] = not denied
            if denied:
                reasons.append(f"capabilities not permitted: {sorted(denied)}")
        else:
            checks["capabilities_permitted"] = True

        # Signature / trust.
        if require_signature:
            trusted = trusted_keys or []
            verified = any(verify_package(package, key) for key in trusted)
            checks["signature_verified"] = verified
            if not verified:
                if not package.metadata.signature:
                    reasons.append("package is unsigned")
                else:
                    reasons.append("signature does not match any trusted key")
        else:
            checks["signature_verified"] = True

        # Dependency resolution (of the whole registered set).
        resolution = self.resolve()
        pkg_problems = [p for p in resolution.problems
                        if p.startswith(f"{plugin_id}:")
                        or "cycle" in p]
        checks["dependencies_resolved"] = not pkg_problems
        reasons.extend(pkg_problems)

        allowed = all(checks.values())
        return LoadDecision(plugin_id, allowed, checks, tuple(reasons))
