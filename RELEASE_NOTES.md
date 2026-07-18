# Release Notes — Jeevs v1.0.0-rc1

**Date:** 2026-07-18 · **Decision:** GO · **Tests:** 945 passing

The Jeevs architecture (Phases 1–6) is complete and frozen. This first v1.0
release candidate makes it **verifiably** production-ready. Every guarantee
below is backed by a command you can run yourself — nothing is asserted
without evidence.

## Highlights

- **Production certification** (`jeevs.certification`) — architecture
  invariants, public-API compatibility against a committed baseline,
  deployment consistency, and automated security certification. Run it:
  `python -m jeevs.certification`.
- **Benchmark laboratory** (`jeevs.benchmarks`) — a reproducible measurement
  harness over real subsystem operations. Numbers are measured on your
  machine; absolute latencies are machine-dependent by design.
- **Resilience certification** (`jeevs.resilience`) — chaos scenarios that
  inject real faults and record honest recovery modes (automatic / manual /
  none). All six scenarios recover.
- **Enterprise hardening** (`jeevs.hardening`) — load-shedding concurrency
  guard, honest timeout, bounded retry, token bucket, circuit breaker.
- **Observability** (`jeevs.observability`) — one pane of glass over the
  existing telemetry: cost analytics, dashboards, timelines.
- **Developer experience** — nine CI-verified runnable examples plus a doctor
  and a cookbook (`docs/cookbook/`).
- **Ecosystem** (`jeevs.ecosystem`) — plugin scaffolding, a multi-version
  registry, and a sample plugin.
- **Release engineering** (`jeevs.release`) — SemVer tooling, a real CycloneDX
  SBOM, and reproducible Ed25519-signed build manifests.

## Reproduce the certification

```bash
pip install -e '.[api,providers,dev]'
python -m examples.doctor
python -m jeevs.certification
python -m jeevs.resilience
python -m jeevs.benchmarks --scale 50
python -m jeevs.certification.release_main -o release/   # GO/NO-GO
pytest -q
```

## Compatibility

No breaking API/CLI/SDK changes. Every frozen contract from Phases 1–6 is
preserved byte-for-byte; the compatibility certification enforces this against
a committed API baseline.

## Versioning note

The internal package version (`jeevs.__version__`) is `0.1.0` because the
frozen Phase-4 control-plane API declares that version byte-for-byte;
disturbing it would break a frozen contract. The v1.0 milestone is tracked by
this release, the `1.0.0-rc1` tag, and the release orchestrator, which reports
both versions.

## Known limitations

See [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md) — including that
distribution is tested single-machine over a shared durable backend, the
dependency check is an inventory (not a CVE scan), and benchmark latencies are
machine-dependent. These are documented, not hidden.

## Full changelog

See [`CHANGELOG.md`](CHANGELOG.md).
