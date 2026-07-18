# Jeevs Cookbook

Practical, copy-pasteable recipes for building on Jeevs. **Every example here
is a real, runnable module under [`examples/`](../../examples/) that executes
in CI** (`tests/cookbook/test_examples.py`) — if a recipe stops working, the
build goes red. None of them needs an API key; a model key is only required
for model-backed generation.

## Getting started

```bash
git clone <your-fork>/Jeevs-AI && cd Jeevs-AI
pip install -e '.[api,providers,dev]'
python -m examples.doctor          # verify your environment
python -m examples.quickstart      # boot a keyless platform
```

`python -m examples.doctor` checks your Python version, that the package
imports, which optional extras are installed, and that a state directory is
writable — run it first when anything looks off (see
[troubleshooting](./troubleshooting.md)).

## Recipes

| Recipe | Module | What it shows |
|---|---|---|
| Quickstart | `examples.quickstart` | Boot a keyless platform, read Prime health. |
| Distributed queue | `examples.distributed_queue` | Enqueue work, run a worker, collect results. |
| Declarative workflow | `examples.workflow_definition` | Author YAML, compile to an executable plan with loops + approval. |
| Memory recall | `examples.memory_recall` | Write and recall scoped memory records. |
| Scheduler | `examples.scheduler_jobs` | Cron / interval jobs submitted onto the queue. |
| Signed requests | `examples.security_signed_request` | Identity, request signing, verification, RBAC. |
| Artifact provenance | `examples.artifact_provenance` | Content-addressed artifact, signature + integrity. |
| Plugin manifest | `examples.plugin_manifest` | Validate a manifest against the closed capability set. |
| Observability | `examples.observability_dashboard` | Record telemetry, render the dashboard. |

Run any recipe:

```bash
python -m examples.distributed_queue
```

## Cookbooks by surface

- [API cookbook](./api.md) — the FastAPI control plane over one `JeevsPlatform`.
- [SDK cookbook](./sdk.md) — the `JeevsClient` in local and remote modes.
- [CLI guide](./cli.md) — the `jeevs` command-line interface.
- [Plugin cookbook](./plugins.md) — packaging and installing a plugin.
- [Workflow cookbook](./workflows.md) — authoring declarative workflows.
- [Troubleshooting](./troubleshooting.md) — common problems and fixes.
- [Migration guide](./migration.md) — upgrading across versions.
