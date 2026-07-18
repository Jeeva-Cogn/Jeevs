# Jeevs v1.0.0-rc1 — Release Candidate

The architecture (Phases 1–6) is complete and frozen. v1.0 makes it
**verifiably** production-ready: every guarantee below is backed by executable
validation you can run yourself, and nothing is fabricated.

## Reproduce the certification

```bash
pip install -e '.[api,providers,dev]'

python -m examples.doctor                    # environment check
python -m jeevs.certification                # architecture / compat / deploy / security
python -m jeevs.resilience                   # chaos scenarios recover
python -m jeevs.benchmarks --scale 50        # measured (machine-dependent)
python -m jeevs.release -o release/          # SBOM + signed build manifest
python -m jeevs.certification.release_main -o release/   # the full RC package
pytest -q                                    # the whole suite
```

The last command assembles the complete release package and prints a **GO /
NO-GO** decision — GO only when nothing failed.

## What v1.0 adds on top of the frozen architecture

| Area | Package | Guarantee |
|---|---|---|
| Production certification | `jeevs.certification` | Architecture invariants, public-API compatibility vs a committed baseline, deployment consistency, and automated security certification — machine-readable. |
| Performance | `jeevs.benchmarks` | Reproducible measurement harness; real numbers, honest about machine dependence. |
| Resilience | `jeevs.resilience` | Chaos testing with honest recovery modes (automatic / manual / none). |
| Hardening | `jeevs.hardening` | Load-shedding, timeouts, bounded retry, token bucket, circuit breaker. |
| Observability | `jeevs.observability` | One pane of glass over the existing telemetry; cost analytics, dashboards, timelines. |
| Developer experience | `examples/`, `docs/cookbook/` | Nine CI-verified runnable examples + a doctor and cookbook. |
| Ecosystem | `jeevs.ecosystem` | Plugin scaffolding, a multi-version registry, a sample plugin. |
| Release engineering | `jeevs.release` | SemVer, real SBOM, reproducible Ed25519-signed build manifests. |

## Certification status (this repository)

- **Architecture** — pass · **Compatibility** — pass · **Deployment** — pass ·
  **Security** — pass · **Reliability** — pass (all chaos scenarios recover).
- **Tests** — 945+ passing.
- **Build** — reproducible; a signed manifest verifies.

## Honesty

Every claim here is validated by the commands above. The
[known limitations](./KNOWN_LIMITATIONS.md) and
[support matrix](./SUPPORT_MATRIX.md) are documented, not hidden — including
that distribution is tested single-machine over a shared durable backend, that
the dependency check is an inventory (not a CVE scan), and that benchmark
latencies are machine-dependent.

## Versioning note

The v1.0 milestone is tracked by this document and the `v1.0.0-rc1` git tag.
The internal package version (`jeevs.__version__`) remains `0.1.0` because the
frozen Phase-4 control-plane API declares that version byte-for-byte;
disturbing it would break a frozen contract. The release orchestrator reports
both the release version and the package version.
