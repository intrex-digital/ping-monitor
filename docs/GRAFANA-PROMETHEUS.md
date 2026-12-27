# Grafana and Prometheus

Prometheus metrics are disabled by default. Set `PINGMONITOR_METRICS_ENABLED=1` and create an
automation token with the `metrics:read` scope.

Example scrape configuration:

```yaml
scrape_configs:
  - job_name: pingmonitor
    scheme: http
    authorization:
      credentials: "pm_replace_with_token"
      type: Bearer
    static_configs:
      - targets: ["127.0.0.1:8080"]
    metrics_path: /api/metrics
```

Available series use stable state/status labels only:

- `pingmonitor_targets_total`
- `pingmonitor_firing_incidents_total`
- `pingmonitor_target_state{state="up|degraded|down|unknown"}`
- `pingmonitor_probe_workers{status="active|draining|offline"}`

CSV exports use Bearer automation tokens with the `export` scope:

```text
/api/exports?scope=targets
/api/exports?scope=incidents
/api/exports?scope=telemetry
/api/exports?scope=topology
```
