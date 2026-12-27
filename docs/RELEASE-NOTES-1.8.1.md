# PulseMonitor 1.8.1

Manage network lookup tool settings directly from the **Settings** page without editing environment variables or service XML.

## What changed

- **Settings UI controls for lookup tools (`/settings`):**
  - Added **Enable external lookups**, **Enable RDAP & Domain Whois**, **Allow remote port scans**, **SNTP time server**, and **MX DNS resolver** under the **Network lookup tools** section on the Settings page.
  - Changes save to PostgreSQL (`settings` table), apply immediately to the running `ToolService` without restarting the service, and persist across restarts.
  - Air-gapped installs remain unchanged: all external toggles still default to **off (`false`)** unless explicitly enabled in Settings or via environment variables.
- **Tools page link (`/tools`):**
  - Added an **Enable in Settings** link in the External lookups status banner when external lookups are disabled.
- **Backend API (`GET /api/settings`, `PUT /api/settings`):**
  - Extended `SettingsRead` and `SettingsUpdate` with optional lookup configuration fields, validated `sntp_server` and `dns_resolver` hostnames/IPs, and audited lookup setting updates (`settings.updated`).

## Verification

- Backend: `510` unit/API tests pass (`112` PostgreSQL integration tests skipped without a local DB, `3` live-network tests deselected), `ruff` and `mypy` clean on `app/` and updated tests.
- Frontend: `20` test files / `74` tests pass (`vitest`), `eslint`, `tsc --noEmit`, `prettier` (on updated files) and `vite build` pass.
- Packaged version is `1.8.1`.
