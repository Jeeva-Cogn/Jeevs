# Troubleshooting

Run the doctor first — it checks the most common setup problems:

```bash
python -m examples.doctor
```

| Symptom | Cause | Fix |
|---|---|---|
| `ModuleNotFoundError: jeevs` | Package not installed in the active env. | `pip install -e '.[api,providers,dev]'` |
| `python-version` check fails | Python < 3.11. | Install Python 3.11+ and recreate the venv. |
| API returns 503 on `/api/v1/health` | Platform not started, or Prime unhealthy. | Check startup logs; ensure the state dir is writable. |
| Model-backed generation errors with "no provider" | No `ANTHROPIC_API_KEY`. | Export the key; reads work without it, generation does not. |
| `SecretError: invalid secret name` | Secret name not `^[a-z0-9][a-z0-9._-]{0,63}$`. | Use lowercase, dot/dash/underscore names. |
| Secrets unreadable after restore | `vault.key` missing. | Restore `vault.key` before the platform starts (see disaster recovery). |
| Queue raises `QueueError: backpressure` | Queue at `max_depth`. | Add workers or raise the bound; backpressure is intentional. |
| Multi-replica API sees inconsistent state | Per-pod SQLite volume. | Use a shared Postgres/Redis backend for >1 replica. |
| `WorkflowError: disallowed construct` | A condition used a call/attribute/import. | Conditions may reference variables and operators only. |
| Certification fails `api-compatibility` | A public symbol was removed. | Restore it, or intentionally re-baseline with `write_baseline()`. |

## Verifying an install end to end

```bash
python -m examples.quickstart              # boots a platform
python -m jeevs.certification              # architecture/compat/deploy/security
python -m jeevs.resilience                 # chaos scenarios recover
python -m jeevs.benchmarks --scale 20      # measured, machine-dependent
```

If all four exit 0, the install is healthy. See the
[disaster recovery runbook](../../deploy/DISASTER_RECOVERY.md) for
production-failure procedures.
