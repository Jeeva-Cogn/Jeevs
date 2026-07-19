# CI/CD and supply chain

Pipelines run the **real** validation this repository ships.

- **GitHub Actions** — `.github/workflows/ci.yml`: install, lint, type-check,
  `pytest`, the doctor, production + resilience certification, the release
  candidate GO/NO-GO, and SBOM generation + `pip-audit`.
- **GitLab CI** — `.gitlab-ci.yml`: the same stages.

Other systems (Azure DevOps, Jenkins) run the identical commands:

```bash
pip install -e '.[api,providers,dev]'
pytest -q
python -m jeevs.certification            # architecture / compat / deploy / security
python -m jeevs.resilience               # chaos scenarios
python -m jeevs.release -o release/      # SBOM + reproducible signed build manifest
python -m jeevs.certification.release_main -o release/   # full RC package, GO/NO-GO
```

## Supply chain

- **SBOM**: `python -m jeevs.release` emits a real CycloneDX SBOM from the
  installed environment.
- **Dependency audit**: `pip-audit` (advisory; not bundled).
- **Signed builds**: `jeevs.release` produces reproducible, Ed25519-signable
  build manifests.
