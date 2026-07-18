# Disaster Recovery

This runbook covers backup, restore, and failure recovery for a Jeevs
deployment. It reflects what the software actually does — the durable state,
the recovery mechanisms already built into the platform, and the honest
limits of each.

## What must be protected

All durable state lives under the platform state directory (`JEEVS_STATE_DIR`,
default `/var/lib/jeevs`) or in the configured persistence backend:

| State | Location | Why it matters |
|---|---|---|
| Key/value store | `kv/` (SQLite) or Postgres/Redis | sessions, projects, API keys, secrets, settings, queues, worker registry, scheduler jobs |
| Memory store | `memory/memory.db` | project/knowledge/preference memory |
| Run store | `workflow/runs.db` | workflow run state + crash-recovery snapshots |
| Vault key | `vault.key` (0600) | **decrypts every stored secret** |
| Artifact blobs | `artifacts/` or object storage | build outputs, reports |

**The vault key is the single most critical asset.** Losing it makes every
stored secret unrecoverable; leaking it exposes them all. Back it up
separately, encrypted, ideally in a KMS rather than on the node.

## Backup

- **Single-node (SQLite backend):** snapshot the state directory. SQLite is
  in WAL mode, so use `sqlite3 <db> ".backup"` or stop the pod briefly for a
  consistent copy; copy `vault.key` to a separate encrypted location.
- **Shared backend (Postgres/Redis):** use the backend's native backup
  (`pg_dump`, Redis RDB/AOF). Back up the vault key independently.
- **Artifacts:** the blob store is content-addressed and deduplicated;
  back up the blob directory or replicate the object-storage bucket.

Schedule backups with the platform's own scheduler (a cron job that triggers
your backup command) or an external cron — the frequency should match your
tolerated data loss (RPO).

## Restore

1. Provision a fresh deployment with the same image and configuration.
2. Restore the persistence backend (state directory or database) from backup.
3. Restore `vault.key` to the state directory (0600) **before** the platform
   starts, or inject it from your KMS.
4. Start the control plane. On boot it re-reads the run store; any workflow
   that was mid-flight is reported as unfinished (see limits below).
5. Verify: `GET /api/v1/health` returns healthy, `GET /api/v1/metrics` shows
   the expected counts, and `jeevs workflow list` shows recoverable runs.

## Built-in recovery mechanisms

The platform already recovers from several failure modes without manual
intervention:

- **Worker loss.** The coordinator's recovery loop reaps workers that stop
  heartbeating and requeues the tasks they held (Phase 6A). A replacement
  worker claims the requeued work. No task is lost as long as the shared
  queue survives.
- **Crash recovery of runs.** Every workflow transition is snapshotted to the
  run store; after a restart, saved runs are reconstructed. Note the honest
  limit: Prime's public API has no mid-run resume, so a directive that was
  executing when the process died is reported as unfinished, not silently
  resumed.
- **Audit integrity.** The secure audit log is a hash chain;
  `verify_integrity()` detects and pinpoints any tampering after a restore.
- **Memory replication and sync.** With a replicated memory store and the
  journal, a rebuilt replica syncs to the shared journal's state
  incrementally (Phase 6C).

## Failure scenarios

| Scenario | Recovery |
|---|---|
| Single API pod crashes | Kubernetes restarts it (liveness probe); the Service routes around it (readiness probe). No data loss. |
| API pod is wedged | Liveness probe fails → restart. |
| Worker node dies | Coordinator reaps it and requeues its tasks; a healthy worker resumes them. |
| Node/volume loss (single-node) | Restore state directory + vault key from backup. |
| Shared DB failure | Fail over to a DB replica; the control plane is stateless over it, so replicas reconnect. |
| Vault key lost | Secrets are unrecoverable — rotate all provider credentials and re-store them. This is why the key is backed up separately. |
| Region outage | Restore from off-region backup into a new cluster; re-point DNS. RTO depends on backup restore time. |

## Scaling and rolling updates

- **Horizontal scale:** the control plane is stateless over the shared
  backend, and workers coordinate over the shared queue, so adding replicas
  (HPA) genuinely increases throughput. Use a shared Postgres/Redis backend
  rather than the per-pod SQLite volume when running more than one replica.
- **Rolling updates:** the Deployment uses `maxUnavailable: 0`, so a new
  version rolls out without dropping capacity; readiness probes hold traffic
  until each new pod is healthy. Roll back with `kubectl rollout undo` or
  `helm rollback`.

## Testing recovery

Recovery you have not tested is a hope, not a plan. Regularly:

1. Restore a backup into a scratch namespace and verify `/api/v1/health`.
2. Kill a worker mid-task and confirm the coordinator requeues its work.
3. Run `verify_integrity()` on the secure audit log after a restore.
4. Practice a `helm rollback` to the previous release.
