# QA Report

> **Historical.** This is the 1.0.2 report. Three of the items it lists as unverified — the uninstaller,
> the upgrade backup and installer failure handling — were later found to be defects. The current
> report is `docs/QA-REPORT-1.1.0.md`, and the defect list is `docs/GAP-ANALYSIS.md`.

**Date:** 11 December 2026  
**Scope:** Phases 1 to 9  
**Build tested:** `installer/output/PulseMonitor/PulseMonitor.exe` (44.0 MB), built by `installer/scripts/build-app.ps1`

This records what was checked, how, and what could not be checked on the machine the build was made
on. A claim is only made here for something that actually ran.

## 1. Automated suites

| Suite | Command | Result |
|---|---|---|
| Backend tests | `python -m pytest` | **318 passed**, 3 deselected (live and integration markers) |
| Backend types | `python -m mypy .` | **clean**, 103 files, strict |
| Backend style | `python -m ruff check .` and `ruff format --check` | **clean**, 105 files |
| Frontend tests | `vitest run` | **58 passed**, 14 files |
| Frontend types | `tsc --noEmit` | **clean** |
| Frontend style | `eslint .` and `prettier --check` | **clean** |
| Frontend build | `vite build` | **succeeded**, 752 kB bundle |

The integration tests that need PostgreSQL were run against the development instance on
`127.0.0.1:15432`; the `live` tests that send real packets are excluded from the default run by
`addopts` and were exercised separately by the engine and tool tests.

## 2. Packaged application

Started the built executable and fetched each surface with `curl`:

| Request | Expected | Result |
|---|---|---|
| `GET /` | the dashboard | **200**, `text/html`, contains `<div id="root">` |
| `GET /hosts` | the dashboard (client route) | **200**, `text/html` |
| `GET /assets/<built>.js` | the real file | **200**, `text/javascript` |
| `GET /api/auth/session` | refused without a session | **401** |

## 3. End-to-end walk-through

`backend/scripts/qa_smoke.py` drives the running packaged application the way the browser does — HTTP
with the session cookie, plus the live WebSocket. **All 16 checks passed:**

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

The import check sends a real `multipart/form-data` upload, not JSON, so it exercises the same path
the screen uses. The host the check adds uses a free `127.0.0.x` address and is removed again.

Re-run it with:

```
python backend/scripts/qa_smoke.py --base-url http://127.0.0.1:59698 --password "<admin password>"
```

## 4. Defects found and fixed while testing

| Defect | Why it mattered | Fix |
|---|---|---|
| **No WebSocket implementation was installed** (`uvicorn` without `websockets` or `wsproto`) | The live dashboard, the whole of Phase 7, would have failed on a real server with "Unsupported upgrade request". The test suite missed it because Starlette's `TestClient` supplies its own implementation. | `websockets==17.4` added and pinned; package rebuilt at 44.0 MB |
| `--migrate` looked for the migrations one directory too high | The installer's migration step would have failed on every fresh install | Path corrected and the command run successfully |
| `/health` was served by the UI catch-all | A test asserted the old 404 behaviour | The test now asserts the path is never the API answer |

The first one is exactly the kind of fault a unit test cannot see: it lives in the gap between the
test client and the real server. It was found by starting the packaged build.

## 5. Not verified here

These need something this machine does not have. They are **not** claimed as working.

| Item | Blocked by | How to verify |
|---|---|---|
| Inno Setup script compiles | ~~Inno Setup 6 is not installed~~ — resolved: extracted portably with `/PORTABLE=1`, and it compiles with no warnings | `installer/scripts/build-installer.ps1` |
| A clean machine can install it | no administrator rights; **one clean-VM attempt has been made and failed at PostgreSQL start** — the Microsoft Visual C++ runtime was missing. The redistributable is now bundled and installed before any file is copied, so this needs a retest. | install on a clean VM, confirm the dashboard opens |
| Service registers as `LocalService` and survives a reboot | no administrator rights | `sc qc PulseMonitor` after install, then reboot |
| Firewall rule admits the port from another machine | no administrator rights | `netsh advfirewall firewall show rule name="PulseMonitor"` |
| Upgrade backup, uninstall with keep-data | needs an installed copy | install, upgrade with a second build, then uninstall twice |
| 24-hour run and the load test (TASK-041) | time | run for a day with 500 hosts and compare with the 2.61 s baseline |
| Accessibility and security review (TASK-039, 040) | not started | see Phase 10 |

### Field evidence from that clean-VM attempt

The install ran, copied its files and reached the database step, then stopped because PostgreSQL
would not start. That is useful: it shows the wizard, the file copy and the step ordering work, and it
found the one dependency that a build machine always hides — its own Visual C++ runtime. Two changes
came out of it:

- `vc_redist.x64.exe` (14.44.35211) is bundled and installed from `PrepareToInstall`, before any file
  is copied, so a failure leaves the machine untouched. It runs only when `vcruntime140.dll`,
  `vcruntime140_1.dll` or `msvcp140.dll` is missing.
- `init-database.ps1` checks the same three files and fails with a sentence a person can act on,
  instead of "the database server could not be started".

## 7. Installation on this machine (11 December 2026)

The installer itself needs administrator rights, which this session does not have (the account is not
in the Administrators group and runs at Low integrity, so `sc create` is denied). Everything the
installer does apart from registering the service was therefore performed by hand, in the same order,
using the **packaged** application and the **bundled** PostgreSQL:

| Step | Result |
|---|---|
| Copy the packaged application (41 MB) | ✅ |
| `initdb` a new cluster with a generated superuser password | ✅ |
| Start PostgreSQL 17.9 on `127.0.0.1:15434` (bundled binaries) | ✅ |
| Create the role and database | ✅ after fixing a bug, see below |
| Store the connection string with machine-scope DPAPI | ✅ 569 bytes, does not contain the password |
| `--migrate` | ✅ 17 tables |
| `--set-admin-password` | ✅ account `admin` |
| Dashboard, SPA routes, assets | ✅ 200 `text/html`, `/api/*` 401 |
| Full QA walk-through (`qa_smoke.py`) | ✅ **16/16** |
| Engine records pings on schedule | ✅ rows at 5 s intervals, 2 s retries, outage opened and timed |
| Log file written | ✅ `logs/service.log` |
| Stop and restart | ✅ dashboard back, host and data survived, engine resumed, maintenance created 9 partitions |

### Two bugs found by installing it

| Bug | Impact | Fix |
|---|---|---|
| `CREATE ROLE` and `CREATE DATABASE` were sent in a single `psql -c` argument | psql wraps that in one transaction, so `CREATE DATABASE` (which cannot run in a transaction) fails and **the role is rolled back with it**. Every install would fail at the database step. | `init-database.ps1` now runs the two statements as separate `psql` calls and checks each exit code. |
| `--migrate` crashed with a PyInstaller traceback when the database was not reachable | The installer would show a wall of Python rather than something a person can act on. | `migrate()` now reports one line and exits non-zero. |

### What this machine still cannot prove

- **ICMP is blocked for every process in this session** — the sandbox denies raw sockets, so both the
  installed application and a plain interpreter get `Access is denied` from `IcmpCreateFile`. The
  monitor correctly records `error` with that message, times the outage and keeps retrying; hosts show
  Down. This is the environment, not the product: real replies were measured in Phase 2 (2.61 s for
  500 hosts) and the service path was verified in TASK-007.
- Service registration, the firewall rule and reboot survival still need an administrator.

The verification install lives in `.qa-install/` (ignored by git) and listens on `127.0.0.1:59698`
with the password `PulseMonitor-QA-2026!`.



Phases 1 to 8 are implemented and verified by automated suites and by driving the running application
end to end. Phase 9's application changes — the single distributable, the DPAPI-protected credentials
and the setup modes — are implemented and verified. Phase 9's installer scripts are complete but have
never been compiled or run, because that needs Inno Setup and administrator rights on this machine.
