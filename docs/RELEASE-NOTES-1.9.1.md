# PulseMonitor 1.9.1

Fixes an installer failure in `1.9.0` where the setup script's HTTPS `/healthz` check failed against Windows PowerShell's IO-thread certificate validation callback.

## What changed

- **Installer HTTPS readiness probe (`install-service.ps1`):** Replaced the PowerShell `{ $true }` scriptblock `ServerCertificateValidationCallback` in `Wait-DashboardReady` with a compiled C# `RemoteCertificateValidationCallback` (`PulseMonitorTlsBypass`) and `HttpWebRequest` so self-signed TLS probing works reliably inside non-interactive installer shells.
- **Service rollback & failure diagnostics (`install-service.ps1`, `pulsemonitor.iss`):** Stop the `PulseMonitor` service before uninstalling in the failure handler so service logs are not left locked, and prefer `install-service.ps1.output.log` in the failure dialog before falling back to `PulseMonitorService.err.log`.
- Includes all `1.9.0` features: topbar service toggle (`ADR-049`) and HTTPS by default (`ADR-048`).

## Verification

- Verified `Wait-DashboardReady` from `installer/scripts/install-service.ps1` directly against a live Uvicorn HTTPS server with `.NET`-generated self-signed PEM certificates in Windows PowerShell 5.1.
- Packaged version is `1.9.1`.
