# PulseMonitor 1.2.1

Hotfix for CSV/TSV upload on the host import screen.

## What changed

- The browser request helper no longer forces `Content-Type: application/json` onto `FormData`
  uploads. The browser now sets the multipart boundary, so FastAPI receives the `file` field instead
  of rejecting it with **Field required**.
- Added regression tests that a `FormData` request has no JSON content type while ordinary JSON
  requests still do.

## Verified

- Frontend service tests, typecheck, lint and production build pass.
- The backend import endpoint already accepted the same multipart request; the defect was in the
  browser request headers.

## Upgrade

Install [PulseMonitor-Setup.exe](https://github.com/intrex-digital/ping-monitor/releases/download/v1.2.1/PulseMonitor-Setup.exe)
over 1.2.0. The database is backed up and the additive schema is unchanged.

## Known limitations

The 1.2.x release is still the v2 **foundation preview**:

- The 1.1.x engine remains the active monitoring path.
- Targets/Alerts are preview pages; new targets are not monitored until the cutover.
- The 24-hour 500-target soak and v2 cutover are still pending.
- The installer is not code-signed.
