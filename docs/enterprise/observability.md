# Observability

Jeevs exposes the metrics it already records; it invents no series.

- **Prometheus**: `jeevs.observability.render_metrics(registry)` renders the
  frozen `MetricsRegistry` snapshot in Prometheus exposition format. Serve it
  from a `/metrics` endpoint, scrape with Prometheus, dashboard with Grafana.
- **Dashboards / cost / timeline**: `jeevs.observability` composes the Phase-5E
  telemetry (latency, tokens, cost, retries, failures, cache hit rate, spans).
- **OpenTelemetry**: the tracer/timeline model maps onto OTel spans; export via
  the same seam when the OTel SDK is installed (pluggable, not bundled).

All numbers are real; absolute latencies are machine-dependent by design.
