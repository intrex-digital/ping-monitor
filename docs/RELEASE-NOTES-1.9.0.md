# PulseMonitor 1.9.0

Control the background monitoring service directly from the top navigation bar and serve the dashboard over HTTPS by default.

## What changed

- **Topbar Monitoring Service Toggle (`ADR-049`):**
  - Replaced the passive `Live` / `Offline` indicator in the signed-in top navigation bar (`TopBar.tsx`) with an interactive service control button (`Live`, `Service Off`, `Starting`, `Offline`).
  - Clicking the button stops or starts the background `EngineRunner` via `POST /api/monitoring/stop` and `POST /api/monitoring/start` (`GET /api/monitoring/status` polls state), leaving the web dashboard, Live WebSocket channel, and on-demand lookup tools responsive while monitoring is paused.
  - Stopping monitoring preserves the shared SQLAlchemy engine pool (`dispose_db=False`), re-applies stored monitoring settings on restart, and records `monitoring.started` / `monitoring.stopped` audit events.
- **HTTPS by Default (`ADR-048`):**
  - Enabled HTTPS by default (`PINGMONITOR_TLS=1`) on the configured listen address and port (`59698`).
  - Added built-in Windows `.NET` self-signed 2048-bit RSA PEM certificate generation (`app/core/tls.py`, `PulseMonitor.exe --ensure-tls-cert`), stored in `%ProgramData%\PulseMonitor\certs\cert.pem` and `key.pem` with SAN entries for `localhost`, `127.0.0.1`, `::1`, and the host's names/IPs.
  - Supports custom CA-signed certificates via `PINGMONITOR_SSL_CERTFILE` and `PINGMONITOR_SSL_KEYFILE`, and `PINGMONITOR_TLS=0` for local HTTP development.
  - Sets `Secure` on session cookies over HTTPS, emits `Strict-Transport-Security: max-age=31536000` over HTTPS, updates installer `/healthz` probes and desktop/Start Menu shortcuts (`https://localhost:<port>/`), and updates `backend/scripts/qa_smoke.py` for HTTPS and `wss://`.

## Verification

- Backend: `516` unit/API tests pass (`112` PostgreSQL integration tests skipped without a local DB, `3` live-network tests deselected), `ruff` and `mypy` clean on `app/` and updated tests.
- Frontend: `21` test files / `76` tests pass (`vitest`), `eslint`, `tsc --noEmit`, `prettier` (on updated files) and `vite build` pass.
- Packaged version is `1.9.0`.
