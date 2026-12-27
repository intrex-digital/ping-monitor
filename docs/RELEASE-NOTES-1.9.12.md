# PulseMonitor 1.9.12

## What's New

- **Live v2 Targets Probing & Telemetry**:
  - Wired `TargetProbeRunner` (`LocalProbeWorker`, `ProbeScheduler`, `IngestionWriter`, `RollupBuilder`, and `AlertEvaluator`) into the PulseMonitor service lifecycle.
  - Enabled **Targets** now automatically probe on their configured interval/protocol (ICMP, TCP, UDP) and populate **Last RTT**, **Loss (10m)**, **Loss streak**, **Flaps (1h)**, **1m/1h Latency rollups**, **Active incidents**, and **Raw samples** in the Target Detail modal.
  - Creating, updating, pausing, or deleting a Target reloads the probe scheduler immediately without requiring a service restart.
