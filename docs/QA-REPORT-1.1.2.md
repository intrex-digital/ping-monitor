# QA Report — 1.1.2

**Date:** 12 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`, 74.6 MB (78,214,717 bytes), SHA-256
`43dc39ebd6a1fd0a3b2450cd4f30689b17b3f7569db505d6905c639804a13543`; the digest GitHub reports for the
published asset matches.
**Installed on:** this Windows machine (not a sandbox copy), through the real installer, with
administrator rights approved through UAC.

## What was run, and what it produced

### Installation

The self-elevating `Install-PulseMonitor.cmd` removed the previous broken copy, moved old data aside and
ran the setup silently with `/ADDRESS=0.0.0.0 /PORT=59698 /PASSFILE=...`.

| Check | Result |
|---|---|
| Setup exit code | 0 |
| `Get-Service PulseMonitor, PulseMonitorDatabase` | **Running**, **Running**, both **Automatic** |
| Service accounts (`sc qc`) | `NT AUTHORITY\LocalService` for both, `AUTO_START` |
| `GET /healthz` | `{"status":"ready","database":true,"engine":true}` |
| `GET /` | `200`, `text/html` |
| `GET /api/docs`, `/api/openapi.json` | `404` |
| `PulseMonitor.exe --version` as a standard user | `1.1.2` |

The previous three failures are recorded in `docs/QA-REPORT-1.1.1.md` and `docs/GAP-ANALYSIS.md`:
the role/database were created with empty names, the migration was aborted by PowerShell's handling of
native stderr, and a recursive ACL change emptied open log files.

### End-to-end smoke suite

`python backend/scripts/qa_smoke.py --base-url http://127.0.0.1:59698 --password ...`:

```
PASS  an anonymous visitor is refused — 401
PASS  the administrator can sign in — 200
PASS  the session is then accepted — 200
PASS  a host can be added — 201
PASS  the host is listed — 200
PASS  the statistics answer — 200
PASS  a host can be paused — 200
PASS  the event log answers — 200
PASS  the settings can be read and saved — 200
PASS  an import can be previewed — 200
PASS  the host can be removed — 204
PASS  the session can be signed out — 204
PASS  the old session no longer works — 401
PASS  the live channel sends status snapshots — 1 snapshot
PASS  a ping can be started over the API — 202
PASS  the ping output arrives on the same socket — 3 events
```

**All 16 checks passed.** The statistics check failed with 500 in 1.1.1; that is the chart-query defect
fixed here.

### Live monitoring

Two hosts were added through the API and left running:

| Host | Address | Statistics (1 h) | Live state |
|---|---|---|---|
| loopback | `127.0.0.1` | sent 3, received 3, success 100 %, loss 0 % | up, 0 ms |
| public-dns | `8.8.8.8` | sent 2, received 2, success 100 %, loss 0 %, min 29 ms, avg 30.5 ms, max 32 ms | up, 41 ms, loss 8.33 % (would show Warning) |

The live WebSocket snapshot showed both hosts `up`, which proves the engine, tracker, writer and
publisher are all running inside the installed service.

### Network and data placement

| Check | Result |
|---|---|
| Application listener | `0.0.0.0:59698` |
| Database listener | `127.0.0.1:15432` only |
| Dashboard over the LAN address (`192.168.0.103:59698`) | `200` |
| `/healthz` over the LAN address | `404` (loopback only) |
| Built JavaScript asset | `200`, 757,191 bytes |

## What is not verified here

| Item | Why |
|---|---|
| A clean Windows 10/11/Server VM | needs a fresh machine; this machine had previous installs |
| Reboot with nobody signed in | rebooting this machine was out of scope; both services are `Automatic` |
| Upgrade from 1.0.2/1.1.1 over an existing database | not run; the pre-upgrade backup path needs a separate check |
| The 24-hour 500-host soak | time |
| A second physical machine opening the dashboard through the firewall | only one machine available |
| Browser-driven UI tests | not written |

The clean-VM checklist in `docs/RELEASING.md` covers the first, second, third and fifth rows.
