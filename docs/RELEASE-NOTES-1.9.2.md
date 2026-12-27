# PulseMonitor 1.9.2

Reorganizes the **Settings** page (`/settings`) with section tabs, quick timing presets, live diagnostics feedback, toggle switches, and synchronized service controls.

## What changed

- **Section Navigation & Dirty-State Controls (`SettingsPage.tsx`):**
  - Added header sync badges (`Unsaved changes`, `Saved and applied`, `Synchronized`), section filter tabs (`All settings`, `Monitoring`, `Lookup tools`, `Service & security`), and a **Discard changes** button.
- **Monitoring & Thresholds:**
  - Added one-click timing presets (`Fast`, `Balanced`, `Low-noise`), **Restore defaults**, grouped **Probe timing** / **Warning thresholds** panels, and a live **Estimated time to Down** calculation.
- **Network Lookup Tools:**
  - Added an **Air-gapped** / **Outbound Enabled** badge, quick mode buttons, interactive `role="switch"` toggles, and a warning banner with a one-click **Turn master on** action when sub-options are enabled while external lookups are off.
- **Service & Security:**
  - Added a live **Monitoring Service** card (`Running` / `Starting` / `Stopped`, scheduled host count, and **Turn monitoring off / on** synced with the top bar).
  - Upgraded **Administrator Password** with show/hide password toggling, a `12+` character counter, and password confirmation validation.
- Includes all `1.9.1` installer HTTPS readiness fixes and `1.9.0` default HTTPS (`ADR-048`) + topbar service toggle (`ADR-049`).

## Verification

- Backend: `516` unit/API tests pass (`112` PostgreSQL integration tests skipped without a local DB, `3` live-network tests deselected), `ruff` and `mypy` clean on `app/`.
- Frontend: `21` test files / `78` tests pass (`vitest`), `eslint`, `tsc --noEmit`, `prettier` (on updated files), and `vite build` pass.
- Packaged version is `1.9.2`.
