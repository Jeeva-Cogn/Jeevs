"""Smoke test for the Hello Metrics plugin manifest."""

from pathlib import Path

import yaml

from jeevs.plugins.system import PluginManifest


def test_manifest_is_valid() -> None:
    data = yaml.safe_load((Path(__file__).parent / "plugin.yaml").read_text())
    manifest = PluginManifest.model_validate(data)
    assert manifest.id == "hello-metrics"
