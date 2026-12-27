# PulseMonitor 1.9.13

## What's Fixed

- **Service Startup Hotfix (`TargetProbeRunner`)**: Fixed an `AttributeError` (`'LocalProbeWorker' object has no attribute 'start'`) on startup by running `LocalProbeWorker.run(stop_event)` as a managed background task and stopping it cleanly via `stop_event`.
