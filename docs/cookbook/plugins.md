# Plugin cookbook

A plugin extends Jeevs through the closed capability set — it can register at
existing hook points but never invent new authority. Runnable example:
[`examples.plugin_manifest`](../../examples/plugin_manifest.py).

## The manifest (`plugin.yaml`)

```yaml
id: acme-metrics                 # ^[a-z][a-z0-9-]{2,63}$
name: Acme Metrics Exporter
version: 1.2.0                    # semver major.minor.patch
description: Exports custom engineering metrics.
entry_point: acme_metrics.plugin # module exposing activate()/deactivate()
capabilities: [metrics, events]  # from the closed capability set
requires_jeevs: "0.1"            # minimum OS version (major.minor)
python_dependencies: []
```

The schema is `extra="forbid"` — an undeclared key is a validation failure, so
a plugin cannot smuggle undeclared intent. The capability vocabulary is closed:

```
hooks · events · context-source · governance-policy ·
routing-profile · tools · knowledge · metrics
```

`governance-policy` may only *tighten* governance, never loosen it.

## Validate a manifest

```python
from jeevs.plugins.system import PluginManifest

manifest = PluginManifest.model_validate(yaml_dict)
print(manifest.capabilities)
```

## Packaging and versioning

Package a plugin for distribution and check compatibility with the ecosystem
tools — see [`examples.plugin_manifest`](../../examples/plugin_manifest.py) and
the packaging helpers in `jeevs.ecosystem`. Plugins declare a semantic version
and a `requires_jeevs` floor; the marketplace verifies both before loading.
