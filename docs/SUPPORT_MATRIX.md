# Support Matrix

What Jeevs v1.0 supports. Generated from the same source of truth as the release certification (`jeevs.certification.release.SUPPORT_MATRIX`).

## Python

>=3.11

## Persistence backends

| Backend | Status |
|---|---|
| sqlite | supported (single-node default; WAL) |
| postgresql | supported (shared backend for multi-replica / fleets) |
| redis | supported (shared backend) |

## Deployment

| Target | Status |
|---|---|
| docker | supported (multi-stage, non-root, health-checked) |
| docker-compose | supported (single node) |
| kubernetes | supported (Deployment/Service/HPA/PVC manifests) |
| helm | supported (chart under deploy/helm/jeevs) |

## Model providers

| Provider | Status |
|---|---|
| anthropic | supported (official SDK) |
| openai-compatible | supported |
| gemini | supported |

## Distribution

Distribution coordinates over the shared durable KV + event bus; every capability runs on a single machine and is tested there. Multi-writer atomicity across processes requires a transactional backend (PostgreSQL).
