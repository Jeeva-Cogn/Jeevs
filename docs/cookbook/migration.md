# Migration guide

Jeevs follows semantic versioning and freezes its public contracts. Upgrading
within a major version never removes a public symbol, changes a frozen store
protocol, or breaks the API/CLI/SDK surface — the compatibility certification
(`python -m jeevs.certification --select compatibility`) enforces this against
a committed API baseline, so a breaking change fails CI before it ships.

## Compatibility policy

| Change | Allowed in a… |
|---|---|
| Add a public symbol, endpoint, or CLI command | minor release |
| Add an optional parameter with a default | minor release |
| Remove or rename a public symbol | major release only |
| Change a frozen store protocol (`KeyValueStore`, `MemoryStore`, `RunStore`) | never within a major line |
| Tighten governance / security defaults | any release (fail-closed is a feature) |

## Upgrading

1. Read the [changelog](../../CHANGELOG.md) for the target version.
2. Upgrade the package: `pip install -U 'jeevs[api,providers]'`.
3. Run the doctor and certification:
   ```bash
   python -m examples.doctor
   python -m jeevs.certification
   ```
4. Restore state as-is — the persistence backend and `vault.key` are
   forward-compatible within a major line; no migration step is required for
   the durable stores.

## Checking your own code against a new release

The public API surface is snapshotted in
`jeevs/certification/api_baseline.json`. To see what a release added:

```python
from jeevs.certification import public_surface, load_baseline  # via compatibility
```

Additions are safe; if the compatibility check reports a *removal*, that is a
breaking change and will be documented in the changelog under a major version.
