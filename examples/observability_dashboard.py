"""Observability: record telemetry and render the dashboard.

    python -m examples.observability_dashboard
"""

from __future__ import annotations

from typing import Any


async def main() -> dict[str, Any]:
    from jeevs.autonomy.telemetry import TelemetryCollector
    from jeevs.observability import build_snapshot, render_dashboard

    telemetry = TelemetryCollector()
    with telemetry.tracer.span("plan", trace_id="demo"):
        pass
    with telemetry.tracer.span("execute", trace_id="demo"):
        pass
    telemetry.record_task(status="succeeded", duration_seconds=0.4)
    telemetry.record_task(status="succeeded", duration_seconds=0.6)
    telemetry.record_latency(0.12, operation="plan")
    telemetry.record_tokens(1200, model="claude-opus-4-8")
    telemetry.record_cost(0.06, model="claude-opus-4-8")
    telemetry.record_cache(hit=True)
    telemetry.record_cache(hit=False)

    snapshot = await build_snapshot(telemetry)
    dashboard = render_dashboard(snapshot)
    print(dashboard)

    return {
        "total_tokens": snapshot.cost["total_tokens"],
        "cache_hit_rate": snapshot.telemetry["cache_hit_rate"],
        "dashboard_lines": len(dashboard.splitlines()),
    }


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
