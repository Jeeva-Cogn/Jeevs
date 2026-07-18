# Support

## Getting help

1. **Run the doctor** — most setup problems are diagnosed instantly:
   ```bash
   python -m examples.doctor
   ```
2. **Read the cookbook** — [`docs/cookbook/`](docs/cookbook/) has runnable
   recipes and a [troubleshooting matrix](docs/cookbook/troubleshooting.md).
3. **Check the support matrix** — [`docs/SUPPORT_MATRIX.md`](docs/SUPPORT_MATRIX.md)
   lists supported Python versions, backends, deployment targets, and
   providers.
4. **Review known limitations** — [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md).

## Verifying your installation

```bash
python -m examples.quickstart              # boots a platform
python -m jeevs.certification              # architecture/compat/deploy/security
python -m jeevs.resilience                 # chaos scenarios recover
pytest -q                                  # full test suite
```

If all pass, your installation is healthy.

## Reporting bugs

Open an issue using the bug-report template. Include your platform, Python
version (`python -m examples.doctor` output), and a minimal reproduction.

## Reporting security issues

**Do not** file security issues publicly — see [`SECURITY.md`](SECURITY.md).

## Documentation

- Architecture: [`docs/README.md`](docs/README.md)
- Control plane / API / CLI / SDK: [`docs/control-plane/`](docs/control-plane/)
- Distributed & production: [`docs/distributed/architecture.md`](docs/distributed/architecture.md)
- Deployment & disaster recovery: [`deploy/`](deploy/)
