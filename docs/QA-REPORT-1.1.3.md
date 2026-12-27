# QA Report — 1.1.3

**Date:** 12 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`, 78,230,856 bytes, SHA-256
`302bf9b64c3d1d3141903aa317ddf9977201eb9e440a1300ad3ea4611cd2c60c`.

## Installation

Upgraded in place over 1.1.2 on this machine through the real installer (UAC approved), not a sandbox
copy.

| Check | Result |
|---|---|
| Setup | completed; `/healthz` ready afterwards |
| Services | `PulseMonitor` and `PulseMonitorDatabase` **Running**, `Automatic` |
| `PulseMonitor.exe --version` | `1.1.3` |
| Existing hosts | preserved: **CLOUDFLARE DNS (1.1.1.1)** and **GOOGLE DNS (8.8.8.8)** |
| Served bundle | new CSS asset; contains `--color-primary:#3f7f8c`, no `#4f46e5` |

The upgrade initially failed because the port check saw the running service on 59698. The check is now
skipped when an existing install is being replaced; the retry succeeded.

## End-to-end

`python backend/scripts/qa_smoke.py` against the installed service: **16/16 passed** (sign in, hosts,
statistics, pause, log, settings, import preview, removal, sign-out, live snapshot, streamed ping).

### Grid data

`GET /api/hosts/export` returned:

```
Description,Host,Group,Status,Latency (ms),Sent,Received,Loss %,Last 10M Sent,Last 10M Received,Last 10M Loss %,Status Duration (s),Time,Enabled,Notes
CLOUDFLARE DNS,1.1.1.1,,up,6,19,17,10.53,19,17,10.53,93,2026-12-11 17:50:01,yes,
GOOGLE DNS,8.8.8.8,,up,28,17,16,5.88,17,16,5.88,93,2026-12-11 17:50:01,yes,
```

### Reset

A temporary host `reset-check` (127.0.0.1) was added, reset through
`POST /api/hosts/3/reset` (**204**), and deleted. Its status duration restarted from 7 s to 2 s and
its counters started again from the next ping, which shows the tracker and stored results were both
cleared.

### Appearance

The person who requested the grid confirmed on screen that the layout and the teal theme are right.

## Automated checks

| Suite | Result |
|---|---|
| Backend `pytest -m "not live"` | 288 passed (including the new counter and route tests) |
| Backend ruff / mypy | clean |
| Frontend Vitest | 68 passed (17 files) |
| Frontend TypeScript / ESLint / Prettier | clean |
| Installer compile | successful |

## Not verified

- A clean Windows VM, a reboot with nobody signed in, a second physical machine through the firewall,
  the 24-hour 500-host soak and browser-driven E2E automation remain open (`docs/RELEASING.md`).
