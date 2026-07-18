"""Extension templates — scaffold a valid Jeevs plugin in one call.

``scaffold_plugin`` returns a complete, ready-to-edit plugin skeleton: the
frozen ``plugin.yaml`` manifest, the marketplace sidecar, an entry module with
``activate``/``deactivate``, a README, and a test. The generated manifest and
metadata validate against the real schemas (that is asserted in the tests), so
a scaffolded plugin is loadable from the moment it is written.
"""

from __future__ import annotations

from pathlib import Path

from jeevs.plugins.system import Capability

_ENTRY_TEMPLATE = '''\
"""Entry point for the {name} plugin."""

from __future__ import annotations

from typing import Any


def activate(context: Any) -> None:
    """Called when the plugin is loaded. Register capabilities here.

    ``context`` exposes the seams this plugin declared in ``capabilities``
    (hooks, events, metrics, ...). A plugin may only tighten governance,
    never loosen it."""
    # Example: emit a custom metric when the plugin activates.
    metrics = getattr(context, "metrics", None)
    if metrics is not None:
        metrics.count("{id_underscore}.activations", 1.0)


def deactivate(context: Any) -> None:
    """Called when the plugin is unloaded. Release resources here."""
'''

_MANIFEST_TEMPLATE = """\
id: {id}
name: {name}
version: {version}
description: {description}
entry_point: {entry_point}
capabilities:
{capabilities_block}
requires_jeevs: "{requires_jeevs}"
python_dependencies: []
"""

_METADATA_TEMPLATE = """\
author: {author}
license: {license}
homepage: ""
tags: []
plugin_dependencies: []
"""

_README_TEMPLATE = """\
# {name}

{description}

## Capabilities

{capabilities_list}

## Development

```bash
python -m examples.plugin_manifest    # validate a manifest
```

Built against Jeevs {requires_jeevs}.
"""

_TEST_TEMPLATE = '''\
"""Smoke test for the {name} plugin manifest."""

from pathlib import Path

import yaml

from jeevs.plugins.system import PluginManifest


def test_manifest_is_valid() -> None:
    data = yaml.safe_load((Path(__file__).parent / "plugin.yaml").read_text())
    manifest = PluginManifest.model_validate(data)
    assert manifest.id == "{id}"
'''


def scaffold_plugin(
    plugin_id: str, *, name: str = "", description: str = "",
    version: str = "0.1.0", capabilities: tuple[Capability, ...] = ("metrics",),
    author: str = "Your Name", license: str = "MIT",
    requires_jeevs: str = "0.1",
) -> dict[str, str]:
    """Return a ``{relative_path: file_contents}`` plugin skeleton."""
    if not capabilities:
        raise ValueError("a plugin must declare at least one capability")
    display = name or plugin_id.replace("-", " ").title()
    desc = description or f"The {display} plugin."
    module = plugin_id.replace("-", "_")
    entry_point = f"{module}.plugin"
    caps_block = "\n".join(f"  - {c}" for c in capabilities)
    caps_list = "\n".join(f"- `{c}`" for c in capabilities)

    return {
        "plugin.yaml": _MANIFEST_TEMPLATE.format(
            id=plugin_id, name=display, version=version, description=desc,
            entry_point=entry_point, capabilities_block=caps_block,
            requires_jeevs=requires_jeevs),
        "marketplace.yaml": _METADATA_TEMPLATE.format(
            author=author, license=license),
        f"{module}/__init__.py": "",
        f"{module}/plugin.py": _ENTRY_TEMPLATE.format(
            name=display, id_underscore=module),
        "README.md": _README_TEMPLATE.format(
            name=display, description=desc, capabilities_list=caps_list,
            requires_jeevs=requires_jeevs),
        "test_manifest.py": _TEST_TEMPLATE.format(name=display, id=plugin_id),
    }


def write_scaffold(target_dir: Path, plugin_id: str, **options: object
                   ) -> list[Path]:
    """Write a scaffold to disk under ``target_dir``. Returns files written."""
    files = scaffold_plugin(plugin_id, **options)  # type: ignore[arg-type]
    written: list[Path] = []
    for rel, content in files.items():
        path = target_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        written.append(path)
    return written
