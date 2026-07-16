# Plugin System

**Package:** `jeevs/plugins/` · **Boot position:** 12th — after everything a
plugin might extend, before workflow consumes the extended surface.

## Purpose

Plugins extend what the OS can **do** without changing what the OS **is**. A
plugin can add tools, policies, context sources, routing profiles, knowledge,
and hook participants — but it can never add subsystems, invent hook points,
or bypass governance, because every plugin capability flows through the exact
contracts core code uses. The plugin system is how the platform grows for a
decade without its guarantees eroding.

## Anatomy of a plugin

A directory under a configured plugin root (`extensions.plugin_dirs`,
default `plugins/`):

```
plugins/git-tools/
├── plugin.yaml        # manifest — validated against PluginManifest
└── git_tools/         # Python package
    └── plugin.py      # entry point: activate(api) / deactivate()
```

`plugin.yaml` declares: `id` (lowercase, stable), `name`, semver `version`,
`description`, `entry_point` (import path), `capabilities` (see below),
`requires_jeevs` (minimum OS version), and `python_dependencies`.

## Capabilities: the enforced permission boundary

The manifest's `capabilities` list is not documentation — it is enforced.
`activate(api)` receives a `PluginAPI` that **only exposes the declared
capabilities**; an undeclared capability is simply absent from the object the
plugin holds. The capability set is closed (adding a kind is a reviewed
architecture change):

| Capability | Grants |
|---|---|
| `hooks` | register at existing `HookPoint`s (with the plugin id as owner) |
| `events` | subscribe/publish on the bus (custom names namespaced `plugin.<id>.*`) |
| `context-source` | contribute a `ContextSource` to assembly |
| `governance-policy` | add policies — which can only **tighten** decisions (strictest-verdict rule) |
| `routing-profile` | register `ModelProfile`s / `RoutingRule`s |
| `tools` | expose tool implementations to workflow steps (each use still passes `PRE_TOOL_USE`) |
| `knowledge` | contribute knowledge documents |
| `metrics` | emit custom metrics (namespaced) |

The manifest schema itself is strict (`extra="forbid"`): an unknown manifest
key is a validation failure, so a plugin cannot smuggle undeclared intent
past review.

## Lifecycle

```
DISCOVERED → VALIDATED → ACTIVE
                   ↘ DISABLED   (valid, but not on extensions.trusted_plugins)
     any stage ↘ FAILED         (manifest, activation, or runtime error)
```

- **Discovery** scans the roots for `plugin.yaml` at boot.
- **Validation** parses the manifest, checks `requires_jeevs`, and confirms
  the entry point imports.
- **Trust gating**: plugins not on the `trusted_plugins` allowlist load
  `DISABLED` — visible, inert, and requiring an explicit configuration
  change (a reviewed diff) to activate. Code present on disk is not consent
  to run it.
- **Failure containment**: a failing plugin transitions to `FAILED`, its
  hooks are detached in one call (`HookRegistry.detach_owner(id)`), its bus
  subscriptions dropped via their unsubscribe callables, and
  `extension.plugin.failed` is emitted. The OS keeps running; a plugin can
  degrade a capability, never the platform.

## Design rules

1. **Plugins are capabilities, skills are methodology.** Code that *does*
   goes in a plugin; procedure that *guides* goes in a skill. See
   [`skill-system.md`](skill-system.md).
2. **No privileged plugins.** Core ships nothing as a "special" plugin that
   bypasses the capability API; if core needs a power, the power becomes a
   contract.
3. **Version honestly.** `requires_jeevs` pins the OS contract version the
   plugin was built against; the loader refuses mismatches rather than
   guessing.
4. **Everything detachable.** Every registration a plugin makes must be
   reversible, which is why hook registration and bus subscription return
   detach callables.

## Interactions

Governance judges plugin *actions* like anyone's; the hook registry
attributes every plugin hook by owner id; metrics tracks
`extension.plugin_failures.total`; the event log records load/unload/fail
transitions for audit.

## Phase roadmap

Phase 1: manifest schema, capability set, lifecycle states, containment
contract. Phase 3: the loader/registry implementation, `PluginAPI`, and the
first-party plugin set for the target stacks (git/GitHub tooling, FastAPI
scaffolding, Flutter/Android build tooling, deployment).
