"""Marketplace foundation: format, semver, deps, signatures, safe loading."""

import pytest
import yaml

from jeevs.autonomy import (
    DependencyResolver,
    Marketplace,
    MarketplaceError,
    MarketplaceMetadata,
    PluginPackage,
    SemVer,
    compatible_with,
    discover_packages,
    generate_keypair,
    load_package,
    satisfies,
    sign_package,
    verify_package,
)
from jeevs.plugins import PluginManifest


def manifest(plugin_id: str, version: str = "1.0.0", *,
             capabilities=("tools",), requires="0.1") -> PluginManifest:
    return PluginManifest(
        id=plugin_id, name=plugin_id.title(), version=version,
        description="a test plugin", entry_point=f"{plugin_id}.main",
        capabilities=list(capabilities), requires_jeevs=requires)


def package(plugin_id: str, version: str = "1.0.0", *, deps=(),
            capabilities=("tools",), requires="0.1") -> PluginPackage:
    return PluginPackage(
        manifest=manifest(plugin_id, version, capabilities=capabilities,
                          requires=requires),
        metadata=MarketplaceMetadata(author="a", license="MIT",
                                     plugin_dependencies=list(deps)))


# -- semver ---------------------------------------------------------------------

def test_semver_ordering_and_constraints() -> None:
    assert SemVer.parse("1.2.3") < SemVer.parse("1.10.0")
    assert satisfies("1.2.3", ">=1.2.0")
    assert not satisfies("1.2.3", ">=2.0.0")
    assert satisfies("1.4.5", "~=1.4.0")
    assert not satisfies("1.5.0", "~=1.4.0")
    assert satisfies("2.0.0", "==2.0.0")
    with pytest.raises(MarketplaceError):
        satisfies("1.2.3", "not-a-constraint")


# -- signatures (real Ed25519) --------------------------------------------------

def test_sign_and_verify_roundtrip() -> None:
    priv, pub = generate_keypair()
    pkg = package("git-tools")
    signature = sign_package(pkg, priv)
    signed = PluginPackage(
        manifest=pkg.manifest,
        metadata=pkg.metadata.model_copy(update={"signature": signature}))
    assert verify_package(signed, pub) is True


def test_tampered_package_fails_verification() -> None:
    priv, pub = generate_keypair()
    pkg = package("git-tools", "1.0.0")
    signature = sign_package(pkg, priv)
    # Same signature, different version → verification fails.
    tampered = PluginPackage(
        manifest=manifest("git-tools", "1.0.1"),
        metadata=pkg.metadata.model_copy(update={"signature": signature}))
    assert verify_package(tampered, pub) is False


def test_wrong_key_fails_verification() -> None:
    priv, _ = generate_keypair()
    _, other_pub = generate_keypair()
    pkg = package("git-tools")
    signed = PluginPackage(
        manifest=pkg.manifest,
        metadata=pkg.metadata.model_copy(
            update={"signature": sign_package(pkg, priv)}))
    assert verify_package(signed, other_pub) is False


def test_unsigned_package_does_not_verify() -> None:
    _, pub = generate_keypair()
    assert verify_package(package("git-tools"), pub) is False


# -- dependency resolution ------------------------------------------------------

def test_resolution_orders_dependencies_first() -> None:
    resolver = DependencyResolver([
        package("app", deps=("lib >=1.0.0",)),
        package("lib", "1.2.0"),
    ])
    result = resolver.resolve()
    assert result.ok
    assert result.order.index("lib") < result.order.index("app")


def test_missing_dependency_reported() -> None:
    result = DependencyResolver([package("app", deps=("ghost >=1.0.0",))]).resolve()
    assert not result.ok
    assert any("missing dependency 'ghost'" in p for p in result.problems)


def test_unsatisfiable_constraint_reported() -> None:
    result = DependencyResolver([
        package("app", deps=("lib >=2.0.0",)),
        package("lib", "1.0.0"),
    ]).resolve()
    assert not result.ok
    assert any("does not satisfy" in p for p in result.problems)


def test_dependency_cycle_detected() -> None:
    result = DependencyResolver([
        package("alpha", deps=("bravo >=1.0.0",)),
        package("bravo", deps=("alpha >=1.0.0",)),
    ]).resolve()
    assert not result.ok
    assert any("cycle" in p for p in result.problems)


# -- compatibility --------------------------------------------------------------

def test_compatibility() -> None:
    assert compatible_with("0.1", "0.1") is True
    assert compatible_with("0.1", "0.5") is True       # same major, higher minor
    assert compatible_with("0.5", "0.1") is False      # OS too old
    assert compatible_with("1.0", "0.9") is False      # different major


# -- safe loading ---------------------------------------------------------------

def test_load_decision_all_checks_pass() -> None:
    priv, pub = generate_keypair()
    market = Marketplace(os_version="0.1")
    pkg = package("git-tools", capabilities=("tools",))
    signed = PluginPackage(
        manifest=pkg.manifest,
        metadata=pkg.metadata.model_copy(
            update={"signature": sign_package(pkg, priv)}))
    market.register(signed)
    decision = market.load_decision(
        "git-tools", trusted_keys=[pub], allowed_capabilities=["tools"])
    assert decision.allowed is True
    assert all(decision.checks.values())


def test_load_decision_blocks_untrusted_and_over_privileged() -> None:
    market = Marketplace(os_version="0.1")
    market.register(package("evil", capabilities=("governance-policy",)))
    decision = market.load_decision(
        "evil", trusted_keys=[], allowed_capabilities=["tools"])
    assert decision.allowed is False
    assert decision.checks["signature_verified"] is False
    assert decision.checks["capabilities_permitted"] is False
    assert any("unsigned" in r for r in decision.reasons)
    assert any("not permitted" in r for r in decision.reasons)


def test_load_decision_blocks_incompatible() -> None:
    market = Marketplace(os_version="0.1")
    market.register(package("future", requires="0.9"))
    decision = market.load_decision("future", require_signature=False)
    assert decision.allowed is False
    assert decision.checks["compatible"] is False


def test_load_decision_unknown_package() -> None:
    decision = Marketplace().load_decision("ghost")
    assert decision.allowed is False
    assert "no package" in decision.reasons[0]


def test_duplicate_registration_rejected() -> None:
    market = Marketplace()
    market.register(package("dup"))
    with pytest.raises(MarketplaceError, match="already registered"):
        market.register(package("dup"))


# -- disk format ----------------------------------------------------------------

def test_load_and_discover_packages_from_disk(tmp_path) -> None:
    plugin_dir = tmp_path / "git-tools"
    plugin_dir.mkdir()
    (plugin_dir / "plugin.yaml").write_text(yaml.safe_dump({
        "id": "git-tools", "name": "Git Tools", "version": "1.0.0",
        "description": "git", "entry_point": "git_tools.main",
        "capabilities": ["tools"], "requires_jeevs": "0.1",
    }))
    (plugin_dir / "marketplace.yaml").write_text(yaml.safe_dump({
        "author": "jeeva", "license": "MIT", "tags": ["vcs"],
    }))
    pkg = load_package(plugin_dir)
    assert pkg.plugin_id == "git-tools"
    assert pkg.metadata.author == "jeeva"

    discovered = discover_packages(tmp_path)
    assert [p.plugin_id for p in discovered] == ["git-tools"]


def test_load_package_missing_files(tmp_path) -> None:
    (tmp_path / "broken").mkdir()
    with pytest.raises(MarketplaceError, match="no plugin.yaml"):
        load_package(tmp_path / "broken")
