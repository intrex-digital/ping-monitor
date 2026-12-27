# QA Report — 1.1.4

**Date:** 12 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`, 78,232,295 bytes, SHA-256
`3cacb8378d2400d5725f0fbb2a18a70bb9a4040342a54ab204f96aa71273f791`.

## Installation

Upgraded in place over 1.1.3 through the real installer on this machine.

| Check | Result |
|---|---|
| Setup | completed; `/healthz` ready |
| Services | `PulseMonitor`, `PulseMonitorDatabase` Running, Automatic |
| Version | `1.1.4` |
| Hosts | preserved: CLOUDFLARE DNS (1.1.1.1), GOOGLE DNS (8.8.8.8) |

## Public view and access control

| Check | Result |
|---|---|
| `GET /api/view` without a session | `200`, two hosts |
| Fields returned | description, host, state, latency, loss, status duration |
| Notes / groups in the response | absent |
| `GET /api/hosts` without a session | `401` |
| `POST /api/hosts/reset` without a session | `401` |
| `/view` page | `200`, SPA HTML, renders read-only |
| Sign-in page link | present |

## SPA routes

`/`, `/logs`, `/view`, `/hosts` and `/settings` all return the SPA shell. React Router sends the old
paths to `/`; the console and Logs require a session, `/view` does not.

## End-to-end

`qa_smoke.py` against the installed service: **16/16 passed**.

## Visual checks

Captured at 1600 × 900 through headless Edge, signed in:

- **Dashboard**: no sidebar; top bar with labelled Logs, Public view, Settings, Tools; the four toolbar
  buttons fill the row; full-width numbered grid with Edit/Delete/Reset; the amber warning dot on a
  slow/lossy host.
- **Logs**: dedicated page with its filters and outage table.
- **Public view**: no management actions, refresh notice, read-only table.
- **Add Host**: centred dialog with a close X.
- **Settings** and **Import**: centred, internally scrollable, close X.
- **Phone (390 × 844)**: toolbar 2 × 2, rows as cards, all actions reachable.

## Automated checks

| Suite | Result |
|---|---|
| Backend `pytest -m "not live"` | 290 passed |
| Backend ruff / mypy | clean |
| Frontend Vitest | 60 passed (17 files) |
| Frontend TypeScript / ESLint / Prettier | clean |
| Installer compile | successful |

## Not verified

- A clean Windows VM, a reboot with nobody signed in, a second physical machine through the firewall,
  the 24-hour 500-host soak and browser-driven E2E automation remain open.
