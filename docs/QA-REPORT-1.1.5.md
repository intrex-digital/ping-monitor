# QA Report — 1.1.5

**Date:** 12 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`, 78,224,791 bytes, SHA-256
`ab583088d3704d523e331b47dd1b9db7abfc430c063f46f33a9acdf1e3eca401`.

## Installation

Upgraded in place over 1.1.4 through the real installer on this machine.

| Check | Result |
|---|---|
| Setup | completed; `/healthz` ready |
| Services | `PulseMonitor`, `PulseMonitorDatabase` Running, Automatic |
| Version | `1.1.5` |
| Hosts | preserved: CLOUDFLARE DNS, GOOGLE DNS |

## Landing page and access control

| Check | Result |
|---|---|
| `GET /` without a session | public status page, no password |
| Public page | description, host, status, latency, loss, duration; **Go to Console** button |
| `GET /api/view` without a session | `200` |
| `GET /api/hosts` without a session | `401` |
| `POST /api/hosts/reset` without a session | `401` |
| `/console` without a session | sign-in page, then the console |
| `/view` | redirects to `/` |

## Pages and navigation

The same top bar is on the public page, sign-in, console, Logs, Settings and Tools, with links to
Public, Console, Logs, Settings and Tools. Settings (`/settings`) and Tools (`/tools`) are pages, not
dialogs; the console keeps dialogs only for Add/Edit, Import, host detail, Delete and Reset.

The console was captured at 1600 × 900 with no sidebar; Settings was captured at 1600 × 900 and its
form is capped at a readable width; the public page and the shared top bar were checked on screen.

## End-to-end

`qa_smoke.py` against the installed service: **16/16 passed**.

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
