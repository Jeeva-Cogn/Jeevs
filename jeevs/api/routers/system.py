"""System routes — liveness, health, and metrics.

These are the operational surface a load balancer, orchestrator, or
on-call engineer reads. ``/health`` and ``/metrics`` are unauthenticated
by design (they carry no engineering content, only operational state) so
probes need no credentials; everything else requires a key.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from jeevs.api.security import get_platform
from jeevs.kernel import HealthStatus
from jeevs.platform import JeevsPlatform

router = APIRouter(tags=["system"])


@router.get("/health")
async def health(platform: JeevsPlatform = Depends(get_platform)) -> dict:
    """Aggregate health: the platform, Prime, and every plugin."""
    prime_health = platform.prime.health()
    plugin_health = platform.runtime.health.snapshot()
    unavailable = [p for p, h in plugin_health.items() if not h["available"]]
    status = HealthStatus.HEALTHY
    if not platform.started or prime_health.status is HealthStatus.UNHEALTHY:
        status = HealthStatus.UNHEALTHY
    elif prime_health.status is HealthStatus.DEGRADED or unavailable:
        status = HealthStatus.DEGRADED
    return {
        "status": status.value,
        "started": platform.started,
        "backend": platform.backend_name,
        "prime": {"status": prime_health.status.value,
                  "detail": prime_health.detail},
        "plugins": {"total": len(plugin_health), "unavailable": unavailable},
        "model_backed": type(platform.cognition).__name__ != "MissingCognition",
    }


@router.get("/metrics")
async def metrics(platform: JeevsPlatform = Depends(get_platform)) -> dict:
    """Operational counters: submissions, escalations, observed steps."""
    submissions = platform.submissions.values()
    return {
        "submissions": {
            "total": len(platform.submissions),
            "concluded": sum(1 for s in submissions if s.report is not None),
            "failed": sum(1 for s in submissions if s.error),
        },
        "escalations_pending": len(platform.prime.escalations.pending()),
        "steps_observed": len(platform.observations.steps),
        "directives_observed": len(platform.observations.directives),
        "plugins": platform.runtime.health.snapshot(),
    }
