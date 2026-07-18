"""Ecosystem: scaffolding produces loadable plugins; the registry indexes them.

The scaffolder must emit skeletons that validate against the *real* manifest
and marketplace schemas and load as packages — a template that produces an
invalid plugin is worse than none. The registry must index multiple versions
and select correctly by latest / constraint / compatibility.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from jeevs.autonomy.marketplace import (
    MarketplaceMetadata,
    PluginPackage,
    load_package,
)
from jeevs.ecosystem import (
    EcosystemError,
    EcosystemRegistry,
    scaffold_plugin,
    write_scaffold,
)
from jeevs.plugins.system import PluginManifest

# -- scaffolding -------------------------------------------------------------

def test_scaffold_produces_a_valid_manifest() -> None:
    files = scaffold_plugin("acme-tools", description="Acme tools.",
                            capabilities=("tools", "metrics"))
    manifest = PluginManifest.model_validate(yaml.safe_load(files["plugin.yaml"]))
    assert manifest.id == "acme-tools"
    assert set(manifest.capabilities) == {"tools", "metrics"}
    metadata = MarketplaceMetadata.model_validate(
        yaml.safe_load(files["marketplace.yaml"]))
    assert metadata.author
    # Entry module and its package marker are generated.
    assert "acme_tools/plugin.py" in files
    assert "def activate" in files["acme_tools/plugin.py"]
    assert "def deactivate" in files["acme_tools/plugin.py"]


def test_scaffold_requires_a_capability() -> None:
    with pytest.raises(ValueError):
        scaffold_plugin("empty", capabilities=())


def test_written_scaffold_loads_as_a_package(tmp_path) -> None:
    write_scaffold(tmp_path, "acme-tools", description="Acme tools.",
                   capabilities=("tools",))
    package = load_package(tmp_path)
    assert package.plugin_id == "acme-tools"
    assert package.version == "0.1.0"


def test_committed_sample_plugin_is_valid() -> None:
    sample = Path(__file__).resolve().parents[2] / "examples/plugins/hello-metrics"
    assert sample.is_dir(), "sample plugin must be committed"
    package = load_package(sample)
    assert package.plugin_id == "hello-metrics"
    assert "metrics" in package.manifest.capabilities


# -- registry ----------------------------------------------------------------

def _package(plugin_id: str, version: str, *, requires: str = "0.1",
             deps: tuple[str, ...] = ()) -> PluginPackage:
    manifest = PluginManifest(
        id=plugin_id, name=plugin_id.title(), version=version,
        description="x", entry_point=f"{plugin_id}.main",
        capabilities=["metrics"], requires_jeevs=requires)
    metadata = MarketplaceMetadata(
        author="a", license="MIT", plugin_dependencies=list(deps))
    return PluginPackage(manifest=manifest, metadata=metadata)


def test_registry_indexes_multiple_versions_newest_first() -> None:
    reg = EcosystemRegistry()
    reg.publish(_package("pkg", "1.0.0"))
    reg.publish(_package("pkg", "1.2.0"))
    reg.publish(_package("pkg", "1.1.0"))
    assert reg.versions("pkg") == ["1.2.0", "1.1.0", "1.0.0"]
    assert reg.latest("pkg").version == "1.2.0"


def test_registry_rejects_duplicate_version() -> None:
    reg = EcosystemRegistry()
    reg.publish(_package("pkg", "1.0.0"))
    with pytest.raises(EcosystemError):
        reg.publish(_package("pkg", "1.0.0"))


def test_registry_finds_by_constraint() -> None:
    reg = EcosystemRegistry()
    for v in ("1.0.0", "1.5.0", "2.0.0"):
        reg.publish(_package("pkg", v))
    assert reg.find("pkg", ">=1.0.0").version == "2.0.0"
    assert reg.find("pkg", "<2.0.0").version == "1.5.0"
    assert reg.find("pkg", "==1.0.0").version == "1.0.0"
    assert reg.find("pkg", ">=3.0.0") is None


def test_registry_selects_latest_compatible_os_version() -> None:
    reg = EcosystemRegistry(os_version="0.1")
    reg.publish(_package("pkg", "1.0.0", requires="0.1"))
    reg.publish(_package("pkg", "2.0.0", requires="9.9"))  # needs a future OS
    latest = reg.latest("pkg")
    compatible = reg.latest_compatible("pkg")
    assert latest.version == "2.0.0"          # newest overall
    assert compatible.version == "1.0.0"      # newest that runs here


def test_registry_resolves_dependencies_in_order() -> None:
    reg = EcosystemRegistry()
    reg.publish(_package("base", "1.0.0"))
    reg.publish(_package("app", "1.0.0", deps=("base >=1.0.0",)))
    result = reg.resolve_latest()
    assert result.ok, result.problems
    assert result.order.index("base") < result.order.index("app")


def test_registry_reports_missing_dependency() -> None:
    reg = EcosystemRegistry()
    reg.publish(_package("app", "1.0.0", deps=("missing >=1.0.0",)))
    result = reg.resolve_latest()
    assert not result.ok
    assert any("missing" in p for p in result.problems)
