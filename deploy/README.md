# Deploying Jeevs Software

This directory holds the production deployment artifacts for the Jeevs
control plane: a container image, a local single-node compose file, raw
Kubernetes manifests, and a Helm chart. Everything targets the same entry
point the platform already exposes — the FastAPI control plane
(`jeevs.api:create_app`) serving `/api/v1` — so nothing here changes the
software's behaviour; it only packages and runs it.

> **Honest scoping.** Every distributed capability in Jeevs works on a single
> machine (that is how the test suite exercises it). The artifacts below let
> you run that same software as one container, one pod, or a horizontally
> scaled Deployment. Running more than one replica requires a shared durable
> backend (PostgreSQL/Redis) so the replicas coordinate over the same state —
> see *Scaling out* below. The manifests are production-ready files, not a
> simulation; applying them requires a real container runtime or cluster.

## Contents

| Path | What it is |
|---|---|
| `Dockerfile` | Multi-stage image; non-root; health-checked; runs uvicorn against `jeevs.api:create_app`. |
| `docker-compose.yaml` | Single-node local deployment with a persistent state volume. |
| `kubernetes/` | Raw manifests: Deployment, Service, HPA, PVC. |
| `helm/jeevs/` | Parameterised Helm chart producing the same resources. |
| `DISASTER_RECOVERY.md` | Backup, restore, and failure-recovery runbook. |

## Build the image

```bash
docker build -f deploy/Dockerfile -t jeevs/control-plane:latest .
```

The image installs the package with the `api` and `providers` extras, runs
as the unprivileged `jeevs` user, exposes port 8000, and declares a
`HEALTHCHECK` that hits `/api/v1/health`.

## Run locally (single node)

```bash
docker compose -f deploy/docker-compose.yaml up
```

The control plane comes up on <http://localhost:8000>. State persists in the
`jeevs-state` volume. A model key is optional — reads work without it; only
model-backed generation needs `ANTHROPIC_API_KEY`.

Verify:

```bash
curl -fsS http://localhost:8000/api/v1/health
```

## Deploy to Kubernetes (raw manifests)

```bash
kubectl apply -f deploy/kubernetes/pvc.yaml
kubectl apply -f deploy/kubernetes/deployment.yaml
kubectl apply -f deploy/kubernetes/service.yaml
kubectl apply -f deploy/kubernetes/hpa.yaml
```

The Deployment uses a `RollingUpdate` strategy with `maxUnavailable: 0`, so
new versions roll out without dropping capacity. Three probes gate the pod
lifecycle, all against `/api/v1/health`:

- **startupProbe** — gives a cold start up to 60s before liveness begins.
- **readinessProbe** — holds traffic until the pod is serving.
- **livenessProbe** — restarts a wedged pod.

If you provide a model key, create the secret the Deployment reads (it is
marked `optional`, so this is only needed for model-backed generation):

```bash
kubectl create secret generic jeevs-secrets \
  --from-literal=anthropic-api-key="$ANTHROPIC_API_KEY"
```

## Deploy with Helm

```bash
helm install jeevs deploy/helm/jeevs
```

Override any value, e.g. to pin an image tag and cap autoscaling:

```bash
helm install jeevs deploy/helm/jeevs \
  --set image.tag=1.0.0 \
  --set autoscaling.maxReplicas=6
```

Roll back a bad release with `helm rollback jeevs`.

## Scaling out

The control plane is stateless *over its persistence backend*. With the
default single-node SQLite volume, run exactly one replica. To run more than
one API replica or a worker fleet:

1. Point the platform at a shared PostgreSQL (or Redis) persistence backend
   so every replica reads and writes the same durable state — the same KV
   store the distributed queue, worker registry, and scheduler coordinate
   over.
2. Drop the per-pod PVC in favour of that shared service.
3. Let the HPA scale replicas on CPU/memory. Because workers claim work from
   the shared queue and the coordinator reaps dead workers and requeues their
   tasks, adding replicas genuinely increases throughput without duplicating
   work.

Disaster recovery, backup/restore, and the failure-scenario matrix live in
[`DISASTER_RECOVERY.md`](./DISASTER_RECOVERY.md).
