# Gap Analysis

**Date:** 11 December 2026
**Scope:** every document in `docs/`, the whole codebase at `HEAD` (after `v1.0.2`), the installer, the test suites, and a live run of those suites on this machine.
**Question answered:** what is missing, broken, unproven, or out of step with the documents?

This document does not replace `MEMORY.md` or `TASKS.md`; it is the list of work that those files do not
currently capture. Every claim points at a file and line, or at a command that was actually run.

## How to read it

| Tag | Meaning |
|---|---|
| **Proven** | Reproduced on this machine, or demonstrated by running the code |
| **Code-read** | Established by reading the code path; not reproduced end to end |
| **Unproven** | Nothing in the repository proves it either way |

Severity:

| Severity | Meaning |
|---|---|
| **Blocker** | A shipped release cannot be installed, upgraded, uninstalled or used as advertised |
| **High** | A documented requirement is not met, or data/availability is at risk |
| **Medium** | Correctness or operability gap with a workaround |
| **Low** | Polish, drift, or dead code |

## Status at 1.1.0

This analysis was written against 1.0.2. The 1.1.0 release closed the blockers and most of the gaps;
`docs/QA-REPORT-1.1.0.md` records the evidence. The sections below are kept as the original record.

| Item | Status |
|---|---|
| B1 uninstaller never ran | **Fixed** — script rewritten, AST-checked at build, installer compiles |
| B2 upgrade backup could not authenticate | **Fixed** — `--backup-database` passes the password through the child environment |
| B3 installer reported success after failure | **Fixed** — failures raise, remove partial services, and roll back |
| B4 specific address broke `localhost` | **Fixed** — second loopback socket; address validated in the wizard |
| B5 hostname tools failed | **Fixed** — resolved through the DNS cache before a run |
| B6 chart showed only the newest 300 rows | **Fixed** — 300 buckets over the whole window |
| B7 suite needed a database | **Fixed** — hermetic suite; CI also runs it with PostgreSQL |
| AR1 deleted host wedged the writer | **Fixed** — engine drops the result, persister filters the batch |
| AR2 database down blocked start up | **Fixed** — background retry; `/healthz` reports degraded |
| AR3 `ping_hourly` write-only | **Open, documented** — retained for future reporting, API stops at 7 days |
| AR4 cascade delete cost | **Open** — acceptable at the documented 500-host ceiling; measured only by estimate |
| AR5 no usable health signal | **Fixed** — loopback `/healthz` with database and engine state |
| AR6 log grew without limit | **Fixed** — rotating handler |
| AR7 retention gap after downtime | **Open** — the next maintenance run fills the window; accepted |
| HTTP/security controls (Host, Origin, headers, docs, audit, limits) | **Fixed** — all implemented and tested |
| Logs date filter, host-detail status, connection indicator, `aria-live`, card layout, 4 s messages, loss warning | **Fixed** — implemented and tested |
| CI, installer script validation, regression tests | **Fixed** — `.github/workflows/ci.yml`, AST check, 30+ new tests |
| Documentation drift | **Fixed** — PRD, ARCHITECTURE, SECURITY, MEMORY, README, RELEASING, TASKS, new ADR-012–014 |
| Clean-VM install, 24-hour soak, browser E2E, independent a11y audit | **Open** — the remaining release gates |
| UI bundle size (757 kB) | **Open, low** — Recharts eager import; route-level imports would fix it |
| Database step failing on real machines | **Fixed and verified in 1.1.2** — the role name, migration-stderr and ACL defects were found by installing on the device; 16/16 smoke checks pass |
| Statistics endpoint returning 500 | **Fixed in 1.1.2** — the chart statement never compiled |
| Version 2 probe telemetry and alerting | **Runtime and explicit host-target mapping implemented; PostgreSQL integration, production shadow validation and 24h 500-target soak remain release gates** — see `PROBE-TELEMETRY-AND-ALERTING.md` |

## Current automated state (measured at 1.1.0)

| Check | Command | Result |
|---|---|---|
| Backend lint | `python -m ruff check .` | **clean**, 112 files |
| Backend types | `python -m mypy .` | **clean**, 110 files |
| Backend tests | `python -m pytest` | **282 passed**, 81 skipped (no PostgreSQL), 3 deselected (live ICMP) |
| Frontend tests | `npx vitest run` | **66 passed**, 17 files |
| Frontend types | `npx tsc --noEmit` | **clean** |
| Installer | `build-installer.ps1 -SkipApp` | **compiles**, 74.6 MB |
| CI | `.github/workflows/ci.yml` | present, not yet observed on GitHub |

The pre-1.1.0 run of the same suite failed one test without a database
(`test_unauthorised.py::...gets_past_the_session_check_once_signed_in`, `ConnectionRefusedError`). That
is the state this document originally described; it no longer reproduces.

---

# 1. Release blockers

These would break a real user's install, upgrade or uninstall. All three releases (1.0.0, 1.0.1,
1.0.2) were tagged while `TASKS.md` Phase 10 — the release gate — is still entirely unchecked.

### B1. The uninstaller script cannot run at all (Proven)

`installer/scripts/uninstall-service.ps1:25` reads:

```powershell
 = 'PulseMonitorDatabase'
```

The variable name is missing. PowerShell parses this as a *command* named `=`, so with
`$ErrorActionPreference = 'Stop'` the script dies on that line with:

```
The term '=' is not recognized as the name of a cmdlet, function, script file, or operable program.
```

Consequences:

- Neither the application service nor the database service is removed by the uninstaller.
- `installer/pulsemonitor.iss:347-352` runs this script from `CurUninstallStepChanged`; it fails
  silently (run hidden), Inno continues, and the program files are deleted while two services remain
  registered against executables that no longer exist.
- Line 46 refers to `$databaseService`, which is never assigned anywhere in the file.
- The same typo is present in **v1.0.1 and v1.0.2** (`git show v1.0.1:installer/scripts/uninstall-service.ps1`),
  while `docs/RELEASE-NOTES-1.0.1.md:34` tells users "The uninstaller now removes both services."

**Fix:** `$databaseService = 'PulseMonitorDatabase'`, then prove it by running
`powershell -File installer/scripts/uninstall-service.ps1` against an installed copy before the next
tag. Add a parse check of all `.ps1` files to the build script — `build-installer.ps1` does not do one.

### B2. Upgrading is impossible: the backup asks for a password nobody supplies (Code-read, config proven)

`installer/pulsemonitor.iss:265-281` runs `pg_dump` on an existing install:

```pascal
Args := '-h 127.0.0.1 -p 15432 -U pingmonitor -Fc -f "' + Backup + '" pingmonitor';
```

No `PGPASSWORD` is set anywhere in the script, and the cluster is created with
`--auth-host=scram-sha-256` (`installer/scripts/init-database.ps1:160`). The installed cluster confirms
it: `.qa-install/data/pgdata/pg_hba.conf` has `host all all 127.0.0.1/32 scram-sha-256`. So `pg_dump`
either blocks on an interactive password prompt (the window is hidden) or exits non-zero, and the
installer then stops with "The backup before upgrading failed, so nothing was changed."

**Impact:** no 1.0.x install can upgrade to a later build. This defeats `TASK-037` and PRD success
criterion INS-10.

**Fix:** the application takes the dump itself (`PulseMonitor.exe --backup-database`), reading the
password from the encrypted configuration and passing it to `pg_dump` through the child process
environment. *(Implemented in 1.1.0.)*

### B3. The installer reports success after a failed database or service step (Code-read)

`installer/pulsemonitor.iss:295-307` and `:324-334` show a `MsgBox` when `init-database.ps1` or
`install-service.ps1` fails, then fall through. Inno finishes with "Setup completed successfully".

A user on a clean VM therefore ends up with a Start-menu shortcut, a Program Files copy, no database,
no service — and a success message. That is exactly the failure mode the 1.0.1/1.0.2 release notes
were written for, and it is still possible.

**Fix:** record the failure in a variable and call `Abort`/`RaiseException` in `CurStepChanged`, or run
the steps from `PrepareToInstall` and return the message. Separately, gate the final page on a real
health check (see B4).

### B4. A specific listen address breaks `localhost`, the shortcuts and the health check (Code-read)

`backend/app/service.py:152-158` passes one `host=` to uvicorn. `ARCHITECTURE.md:113` requires: *"If
entered, listen on that address and on `127.0.0.1`."* That second binding does not exist.

So if the installer's address page is given anything other than `0.0.0.0`:

- `http://localhost:59698/` fails, including the `[Run]` "Open the dashboard" entry and both shortcuts
  (`installer/pulsemonitor.iss:61-69`), which are hard-coded to `localhost`.
- The service starts and looks healthy (`install-service.ps1:153-156` only checks `Running`), while the
  dashboard is unreachable from the machine that installed it.

**Fix:** either validate that the entered address is one of the machine's addresses and write the
shortcuts with it, or start two uvicorn servers (address + loopback) and smoke-test `/` from
`install-service.ps1` before reporting success.

### B5. On-demand ping and traceroute cannot reach a hostname (Proven)

`backend/app/services/tools.py:139-148` accepts a hostname (`validate_target`), and the UI advertises
one (`frontend/src/features/tools/ToolsPage.tsx:115`, placeholder "10.0.0.1 or a hostname"). The target
is then handed straight to the ICMP pinger (`tools.py:178-180`), which only parses IPv4 literals
(`backend/app/network/icmp.py:190-193`). Measured:

```
accepted target: example.com
ping result: error | 'example.com' is not a valid IPv4 address
```

The monitor engine resolves names through `DnsCache` (`backend/app/monitor/engine.py:248-258`); the
tool service never does. A user typing a hostname gets one red line and no traffic.

**Fix:** inject the same `DnsCache` into `ToolService` and resolve before the loop, then add a test with
a resolver stub that proves the resolved address reaches the pinger.

### B6. The 24-hour and 7-day latency charts show only the last ~25 minutes (Code-read)

`backend/app/repositories/ping_results.py:107-128` returns the newest `limit` rows, and
`backend/app/services/history.py:117` passes `limit=300`. At the default 5-second interval that is 300
× 5 s ≈ **25 minutes**, whatever range is selected.

The statistics block is computed over the whole window (`summary_between`, `ping_results.py:83-105`),
so the numbers and the chart underneath them describe different periods. TASK-027 and PRD feature 4
("selectable time range") are not met for 24h/7d.

**Fix:** aggregate in the database (`date_trunc`/`width_bucket` to ~300 buckets over the window) instead
of taking the newest N rows. Add a test that a 24-hour window yields points spanning the window.

### B7. The default backend test run is not hermetic (Proven)

`backend/tests/conftest.py:1-6` states that the whole suite runs without a database, and
`docs/QA-REPORT.md` reports "318 passed". Today, with no PostgreSQL running:

```
FAILED tests/test_unauthorised.py::test_every_protected_operation_gets_past_the_session_check_once_signed_in
E  ConnectionRefusedError: [WinError 1225] The remote computer refused the network connection
```

The test only stubs `history` and `settings` (`tests/test_unauthorised.py:61-67`); `/api/hosts` and the
import routes still use the real services and hit the database. It is not marked `integration`, so it
is not skipped either. Any CI runner without PostgreSQL is red on the first commit. There is no CI
configuration at all (`.github/` absent), so nobody has noticed.

**Fix:** stub the host and import services in `make_app()` (or point the session factory at a fake), and
add a job that runs `pytest` with no database to keep the claim true.

---

# 2. Requirements traceability (PRD)

Status: **Done** / **Partial** / **Missing**. Only gaps are described.

| PRD requirement | Status | Gap / evidence |
|---|---|---|
| 1. Host management: add, edit, remove, pause, reject invalid & duplicate | **Done** | Server-side normalisation and 409 naming the existing host (`services/hosts.py:58-80,194-198`) |
| 2. Bulk import CSV/TSV, preview, sample | **Partial** | No row-count limit (SECURITY.md says 2,000, code has only a 2 MB cap, `services/importing.py:26`); import re-checks each row with one query per row (`importing.py:215-225`); a 2 MB file can therefore hold ~50k rows and 50k round trips |
| 3. Live monitoring, state, latency, no refresh, **latency graph per host** | **Partial** | The dashboard has no per-host graph (`frontend/src/features/dashboard/DashboardPage.tsx:148-185` is a table only). `PRD.md:43` asks for one; `DESIGN.md:105` describes the dashboard without it. The two documents conflict and the code follows DESIGN |
| 4. Ping statistics TX/RX/success/loss/min/avg/max, selectable range | **Partial** | Numbers are correct for the window; the chart is not (B6). `ping_hourly` is written but never read, so data older than 7 days cannot be reached even though it is retained for a year (`api/monitoring.py:107-141`) |
| 5. Up/down log with duration, **filter by host, status and date range** | **Partial** | The API accepts `start`/`end` (`api/monitoring.py:144-157`) but the Logs screen has no date filter and the client type has no such fields (`frontend/src/services/monitoring.ts:12-16`, `features/logs/LogsPage.tsx:11-20`). PRD `LOG-02` cannot pass |
| 6. On-demand ping & traceroute, searchable/filterable | **Partial** | Search and filter are there; hostnames do not work (B5); the "summary" expected by `TEST_PLAN.md:80` (average/loss at the end of a run) is not produced — only a "Finished" badge (`ToolsPage.tsx:192-196`) |
| 7. Web UI, responsive, search/sort/filter, admin login | **Partial** | Search/sort/filter and login are done; under 768 px tables scroll sideways instead of becoming cards (`DESIGN.md:116`); no `aria-live` announcements for Up/Down (`DESIGN.md:134`); no connection indicator in the top bar (`DESIGN.md:101`) |
| 8. Installer: everything, DB, credentials, address, port, auto-start | **Partial** | See B1–B4; also no address-format validation (INS-05), no disk-space check (`ARCHITECTURE.md:104`), no "next free port" for PostgreSQL (`ARCHITECTURE.md:43`) |
| Success criterion 5: 500 hosts at 5 s | **Unproven for the product** | `scripts/benchmark_ping.py` measured the pinger (2.61 s), not the full product with writes; no soak test (TASK-039) |
| Success criterion 9: reboot, monitoring running | **Unproven for the installer** | Verified once for the TASK-007 service (`MEMORY.md:88-94`), never for an installed 1.0.2 |

Later-release items (groups, long-range graphs, report export, config backup/restore) are correctly
absent; there is no backup/restore of configuration other than the pre-upgrade dump, which is not
documented as a user-facing feature.

---

# 3. Architecture and reliability gaps

### AR1. A deleted host can wedge the writer permanently (Code-read, High)

A ping that is in flight when its host is deleted returns to `MonitorEngine._handle`
(`backend/app/monitor/engine.py:269-283`), which submits a row for a `host_id` that no longer exists.
The insert violates the foreign key (`backend/app/models/ping.py:44-46`). `BatchWriter.flush`
(`backend/app/monitor/writer.py:110-123`) puts the whole unwritten batch back and retries it a second
later — with the same bad row, forever. `EventRecorder` has the same shape for an open outage
(`monitor/events.py:107-133`).

There is no attempt cap, no dead-letter, and no filtering of results for unknown hosts, so one delete
during a ping can stop all persistence until restart, filling the 100,000-row buffer and dropping
oldest data. `set_targets` never removes the host from the state tracker either
(`engine.py:149-166`), so its stale status also stays in every live snapshot.

**Fix:** on delete, drop pending results for that host and have the writer discard rows whose host is
gone (filter before insert, count them, log once). Remove the host from the tracker in `set_targets`.
Test: delete a host with a result in flight, then assert later flushes still succeed.

### AR2. The application will not start if the database is not up yet (Code-read, High)

`lifespan` calls `runner.start()` (`backend/app/main.py:54`), which loads hosts
(`monitor/runner.py:93-99`). If PostgreSQL is starting, or has failed, the exception aborts application
startup; uvicorn exits and WinSW restarts it on its failure action. Nothing pings until the database is
up, and nothing serves the dashboard either.

`ARCHITECTURE.md:162` says a slow or unavailable database must not stop pinging. That is true after a
successful start, false before it. A resilient start would serve the API, retry the host load with
backoff, and expose the degraded state.

### AR3. `ping_hourly` is write-only (Code-read, Medium)

`ping_hourly` is inserted and deleted by `app/repositories/maintenance.py` and never selected. The
statistics API reads only `ping_results`. A year of summaries is retained, invisible and untested from
the read side, which is why `RANGES` stops at 7 days (`services/history.py:19-24`). Either expose a
longer range or stop claiming the data is kept for a year (`ARCHITECTURE.md:78`).

### AR4. Deleting a host is an unbounded cascade inside a request (Code-read, Medium)

`hosts.id` cascades to partitioned `ping_results` (`models/ping.py:44-46`). At 500 hosts the design
estimate is ~8.6 million rows/day (`ARCHITECTURE.md:83`), so one host holds roughly 17,000 rows/day and
~120,000 rows over 7 days. `DELETE /api/hosts/{id}` (`api/hosts.py:154-168`) does that synchronously
while the engine keeps inserting into the same partitions. It will be slow and lock-heavy.

### AR5. No health or readiness signal an operator can use (Code-read, Medium)

`GET /api/health` returns a fixed `{"status":"ok"}` (`api/health.py:10-13`) and, by decision, requires a
session (`main.py:129-132`). It therefore cannot tell a monitoring system whether the database or the
engine is alive, and WinSW cannot call it. There is no readiness distinction anywhere, which is why B4's
"service is Running" is treated as success.

### AR6. The service log has no rotation (Code-read, Medium)

`configure_logging` attaches a plain `FileHandler` to `%ProgramData%\PulseMonitor\logs\service.log`
(`backend/app/core/logging.py:22-31`). WinSW's `roll-by-size` applies to the wrapper's own log
(`installer/services/PulseMonitor.xml:36-40`), not this file. The engine logs at INFO per host change and
per settings change, so this file grows without limit for the life of the installation.

### AR7. Retention only runs while the process is up, and never catches up on a gap (Code-read, Low)

`MaintenanceService.run_forever` runs every 15 minutes (`monitor/maintenance.py:22,120-130`). A machine
that is off for two weeks boots with a window of partitions from -1 to +7 days
(`maintenance.py:132-137`) and missing partitions for the days in between; inserts for those days fail
until the next run creates them (the run does create them, so the first minutes after boot can log write
failures).

---

# 4. Security gaps against `docs/SECURITY.md`

| SECURITY.md requirement | Status | Evidence |
|---|---|---|
| Check `Origin` on state-changing requests and WebSocket | **Partial** | WebSocket only (`api/live.py:25-59`); no HTTP middleware exists at all (`main.py:89-137`) |
| Accept only expected `Host` values (DNS rebinding) | **Missing** | No middleware, no allowlist |
| Send CSP, `X-Content-Type-Options`, `frame-ancestors 'none'` | **Missing** | No headers set anywhere |
| Disable API docs in production | **Missing** | `docs_url="/api/docs"`, `openapi_url="/api/openapi.json"` (`main.py:92-93`), reachable without a session |
| Audit log of logins, failures, password changes, host changes, imports, tool use, with source IP | **Missing** | Ad-hoc `logger.info` per service with no client IP and no login/lockout or tool records |
| Minimum ping interval of 1 second | **Missing** | `SettingsUpdate.interval_seconds = Field(gt=0, le=3600)` (`api/monitoring.py:92`); 0.1 s is accepted and pushed into the engine |
| Limit how many tools run at once | **Missing** | `ToolService._tasks` is unbounded (`services/tools.py:132,200-222`) |
| Upload rows ≤ 2,000 | **Missing** | Only bytes are capped (`services/importing.py:185-190`) |
| Session replaced at login, hashed at rest, expires | **Done** | `core/security.py:42-49`, `services/auth.py:143-151,153-173` |
| Cookie `HttpOnly`, `SameSite=Strict` | **Done** | `api/deps.py:62-76` |
| Database loopback only, scram-sha-256, non-superuser role | **Done** | `init-database.ps1:160,171-176`; confirmed in `.qa-install` |
| DPAPI plus restricted file permissions | **Partial** | The DPAPI file is written with inherited ACLs (`core/credentials.py:153-161`); the installer narrows the parent folder (`init-database.ps1:183-191`) but nothing re-checks. `application-password.txt` stays on disk in clear text after the install (`init-database.ps1:41-42,266-267`) |
| Services never `LocalSystem` | **Done** | `install-service.ps1:122-128`, `init-database.ps1:242-250` |
| Firewall opens only the web port, private/domain | **Done** | `install-service.ps1:144-146` |
| Dependency audits before release | **Unproven** | No `pip-audit`/`npm audit` output anywhere, no CI |
| Form input never executed; names rendered as text | **Done** | React text rendering; `validate_target` rejects whitespace (`services/tools.py:89-107`) |

Two further notes:

- HTTP is plain by decision (ADR-010), so the password and session are readable on the LAN. That is
  recorded and accepted, but `SECURITY.md:93` and `RELEASE-NOTES-1.0.2.md` still need the same
  warning as `RELEASE-NOTES-1.0.0.md:47`, which 1.0.2 dropped.
- A machine-scope DPAPI blob is decryptable by any local user. The only thing keeping standard users
  out is the folder ACL, which is why the ACL check belongs in code or in the installer, not just in a
  comment (`core/credentials.py:5-7`).

---

# 5. Network and Windows operations

| Item | Finding |
|---|---|
| Exposure | Default `0.0.0.0` (`core/config.py:27`) plus an opened firewall port means the dashboard is on the LAN over HTTP at first install. It is documented, but there is no first-run warning screen and no way to restrict to loopback without re-running setup |
| ICMP semantics | A host that blocks ICMP is shown as Down with the reason recorded (`network/icmp.py:107-137`); `PRD.md:137` warns about this, the UI does not |
| IPv4 only | `parse_ipv4` everywhere; IPv6 hosts are rejected at validation with a message that only mentions IPv4 (`services/hosts.py:24`). `PRD.md` allows "IP address or hostname" and never says IPv4; `ARCHITECTURE.md:61` says v1 is IPv4. Acceptable, but the UI error should say so |
| DNS | Cache 5 min, failures not cached (`network/dns.py:63-110`) — matches the document. No negative caching means an unresolvable host does a lookup every 5 s per host |
| Traceroute | 30 hops, TTL via `IP_OPTION_INFORMATION`, stops on a responder-less error (`services/tools.py:172-198`); silent hops produce `timeout` lines, which matches `TEST_PLAN.md:81` |
| Database redundancy | A single PostgreSQL service, no standby, no WAL archiving, no scheduled dump. The only backup is the pre-upgrade dump that cannot currently run (B2) |
| Port conflicts | PostgreSQL is fixed to 15432 (`init-database.ps1:29`); `ARCHITECTURE.md:43` promises "or the next free port". If 15432 is taken the database service fails to start and the install reports a database failure |
| Service dependency | `PulseMonitor.xml:21` declares `<depend>PulseMonitorDatabase</depend>`, but `MEMORY.md:98-100` records that this WinSW build ignores parts of the XML; whether the dependency is honoured has not been read back with `sc qc` (only the account and start type are, `install-service.ps1:134-140`) |

---

# 6. QA and test automation gaps

### 6.1 TEST_PLAN items marked `Auto` with no automation

Checked by reading the suites; none of these have a test that would fail if the behaviour regressed.

| ID | Requirement | Status |
|---|---|---|
| AUTH-03 (WebSocket half) | A signed-out WebSocket is refused | **Missing** — no test opens the socket; `origin_is_allowed` is untested |
| MON-05 | Unresolvable hostname recorded as Down with a reason | **Missing** as an API/engine test (only the resolver unit test) |
| MON-06 | TX 100 / RX 95 → 95 % / 5 % | **Partial** — arithmetic tested, not through the API |
| MON-09 | Warning from **loss** over 5 minutes | **Missing** — the feature itself is missing (`warning_loss_percent` is stored but unused, `services/settings.py:22`) |
| IMP-03 | Empty or non-CSV file rejected | **Partial** — parser tested; the route's 422 for a 2 MB+ upload is not |
| IMP-05 | Sample file imports cleanly | **Missing** — sample bytes are asserted, not round-tripped through preview |
| TOOL-04 | `8.8.8.8 & whoami` rejected | **Partial** — whitespace rejection is tested; no injection-shaped matrix |
| UI-01 | No overlap/sideways scroll at 375/768/1440 | **Missing** — no Playwright, no viewport test |
| SEC-03 | Script/formula text rendered as text | **Missing** |
| SEC-04 | Foreign `Origin`/`Host` refused | **Missing** — no Host handling exists to test |
| SEC-05 | Upload over size or row limit rejected | **Partial** — size is coded, not tested; row limit is not coded |
| SEC-07 | Dependency audits clean | **Missing** — no audit run, no CI |
| LOG-01, MON-01/02/03, INS-* | Manual by definition | Correctly manual; still all unchecked |

`TASK-038` (end-to-end tests) is unchecked in `TASKS.md:89`, yet `backend/scripts/qa_smoke.py` is an
end-to-end suite driven by hand and commit `75f70e5` claims it was added. It is not run by any
automation, needs a live server and a password, and is not Playwright — so `TASK-038`'s "main user
flows" are covered only on the API surface, never through the UI.

### 6.2 Missing test infrastructure

- **No CI.** No `.github/workflows`, no pipeline file of any kind. Every "all checks pass" claim is
  manual and point-in-time.
- **No Playwright** (the tool `RULES.md:84` names), no `playwright.config.*`, no `e2e/` folder.
- **No coverage measurement** in either stack.
- **No load or soak harness.** `scripts/benchmark_ping.py` times the pinger only; there is no 500-host
  fake-pinger run through the engine, writer and database, and no 24-hour run. `TASK-039` is open.
- **No installer test.** `build-installer.ps1` compiles; nothing runs the result. The three blockers
  above are all in this blind spot.
- **No contract/schema snapshot** for the API, so the `/stats` vs `/statistics` drift has no guard.

### 6.3 Test-quality observations

- `tests/test_unauthorised.py` reaches the database while claiming not to (B7).
- `tests/test_tools.py:54-56` proves a hostname is *accepted*, never that it is *pinged* — which is why
  B5 is invisible.
- `tests/monitor/test_writer.py` covers partial failure well but not a permanently failing row (AR1).
- `qa_smoke.py` prints PASS/FAIL but has no negative cases beyond the 401 check: no duplicate host, no
  invalid import, no oversized upload, no expired session.
- No test asserts the 300-point chart window or the settings lower bound.

---

# 7. Design gaps against `docs/DESIGN.md`

| Requirement | Status |
|---|---|
| Top bar carries a **connection indicator** (`DESIGN.md:101`) | **Missing** — only the Dashboard shows a disconnected banner (`DashboardPage.tsx:95-99`) |
| Under 768 px, **table rows become cards** (`DESIGN.md:116`) | **Missing** — tables scroll horizontally (`DashboardPage.tsx:149`, `HostsPage.tsx:158`) |
| Announce Up/Down changes to screen readers (`DESIGN.md:134`) | **Missing** — no `aria-live` anywhere in `frontend/src` |
| Success messages disappear after 4 s (`DESIGN.md:92`) | **Missing** — "Saved and applied." stays (`SettingsPage.tsx:137`) |
| Host detail shows **status** (`DESIGN.md:107`) | **Partial** — only a Paused badge (`HostDetailPage.tsx:60-63`); no live Up/Down |
| Warning for high latency **or loss** (`DESIGN.md:55`) | **Partial** — latency only (`DashboardPage.tsx:53,68`) |
| Numbers right-aligned, `—` never `0 ms` (`DESIGN.md:85-86`) | **Done** (`utils/format.ts`) |
| Colour never alone; icon + word (`DESIGN.md:53`) | **Done** (`components/Badge.tsx:31-49`) |
| Reduced motion, 2 px focus ring (`DESIGN.md:132-135`) | **Done** (`index.css:77-93`) |

---

# 8. Documentation drift

The documents describe the system as it was before 1.0.1. The code and the release notes moved on.

| Document | Says | Reality |
|---|---|---|
| `ARCHITECTURE.md:43-44` | Database service is **`PulseMonitorDB`**, runs as **`NetworkService`**, port 15432 or next free | Service is **`PulseMonitorDatabase`**, runs as **`LocalService`** behind WinSW (`init-database.ps1:30,242-250`), fixed port 15432. ADR-006 (`DECISIONS.md:41-45`) still says NetworkService and was never superseded, which `RULES.md:14` requires |
| `ARCHITECTURE.md:90-100` | API table with `GET /api/hosts/{id}/stats` | Actual path is `/api/hosts/{id}/statistics`; `/api/settings`, `/api/settings/password`, `/api/auth/session` and `/api/hosts/import/sample` are undocumented |
| `ARCHITECTURE.md:102-115` | Installer flow step 1 checks disk space; blank address means `0.0.0.0` | No disk-space check; blank address is rejected by the wizard (`pulsemonitor.iss:165-171`) |
| `ARCHITECTURE.md:165` | "The network layer sits behind an interface, so tests can use a fake pinger" | True, but the tool service bypasses name resolution (B5) |
| `README.md:188-189` | Logs at `$env:ProgramFiles\PulseMonitor\logs\service.log` | Logs are in `%ProgramData%\PulseMonitor\logs` (`PulseMonitor.xml:29`) |
| `README.md:176-193` | `Get-Service PulseMonitor` only | There are two services since 1.0.1 |
| `MEMORY.md:310-312` | "Current Task: None. Next: **TASK-011**" | Phases 1–9 are complete; this is 28 tasks stale |
| `MEMORY.md:366-368` | "Next Step: Start **TASK-024**" | TASK-024 through TASK-037 are complete |
| `MEMORY.md:5` / `TASKS.md:1-93` | Phases 1–9 complete, Phase 10 not started | Three releases are tagged, including two hotfixes for installer defects — the release gate was skipped |
| `QA-REPORT.md:5` | Build tested is `installer/output/PulseMonitor/PulseMonitor.exe` | The shipped artifact is `PulseMonitor-Setup.exe`; the report tests the payload, not the installer |
| `QA-REPORT.md:81-108` then `:151-154` | "The Inno Setup script compiles" then "Phase 9's installer scripts ... have never been compiled or run" | Self-contradictory |
| `QA-REPORT.md` | Sections 1–5 then 7 (no 6) | Numbering gap |
| `RELEASE-NOTES-1.0.1.md:34` | "The uninstaller now removes both services" | False at `uninstall-service.ps1:25` (B1) |
| `RELEASE-NOTES-1.0.2.md` | Silent on code signing, single account and plain HTTP | 1.0.0 carried those warnings; users of 1.0.2 do not get them |
| `frontend/package.json:3`, `backend/app/main.py:91` | Version `0.1.0` | Installer is `1.0.2` (`pulsemonitor.iss:18`); there is no single source of version truth |
| `backend/scripts/run_engine.py:11-12` | "the API for that arrives with TASK-019" | TASK-019 shipped |

---

# 9. Governance and process gaps

1. **ADR coverage stopped.** ADR-003…011 are still `Proposed` (`DECISIONS.md:24-74`) while the product
   is at 1.0.2. The largest post-ADR change — hosting PostgreSQL in WinSW as `LocalService` — has no
   ADR at all, and contradicts ADR-006.
2. **The release gate was bypassed.** `TEST_PLAN.md:112-117` requires every test to pass (or an accepted
   exception), no known data-loss or security failure, and clean checks. Phase 10 is entirely open, and
   two of three tags are hotfixes for defects that gate exists to catch.
3. **`TASKS.md` and the git history disagree.** TASK-038 is open while a commit says the end-to-end
   suite was added; Phase 9 is marked complete while its installer still cannot uninstall.
4. **Unconfirmed assumptions are still listed as assumptions** (`PRD.md:125-137`, `MEMORY.md:325-329`) —
   500 hosts, 5 s interval, 3 failures, retention, one account — after three releases.
5. **Dead code that `RULES.md:26` forbids:** `AppLayout.tsx:21-28,86` (`ready` is never false),
   `install-service.ps1:101-105` (identical if/else branches), `scripts/check_installed.py` duplicates
   the HTTP client from `qa_smoke.py` and is untyped.

---

# 10. Missing deliverables

| Deliverable | Where it should be | Status |
|---|---|---|
| User guide (TASK-042) | `docs/` | **Missing** — nothing between README and release notes explains the screens |
| End-to-end UI suite (TASK-038) | `frontend/e2e/` + Playwright | **Missing** |
| Load/soak test (TASK-039) | `backend/scripts/` or a k6/Locust file | **Missing** |
| Security & accessibility review (TASK-040) | `docs/SECURITY-REVIEW.md` | **Missing** |
| Clean-VM test record (TASK-041) | `docs/` | **Missing** |
| CI pipeline | `.github/workflows/` | **Missing** |
| Installer self-test | `installer/scripts/` | **Missing** |
| Changelog / upgrade notes for 1.0.2 users | `docs/` | Partial (release notes only) |

---

# 11. Recommended order of work

Each step is small, testable, and unlocks the next.

| # | Work | Done when |
|---|---|---|
| 1 | Fix `uninstall-service.ps1:25`, add a parse check for every script to `build-installer.ps1` | `powershell -File` on each script parses; uninstall leaves no service, no rule, no files |
| 2 | Fix the upgrade backup (B2): take the dump through `PulseMonitor.exe --backup-database` | Upgrade 1.0.2 → next build keeps hosts/history and writes a dump |
| 3 | Make installer failures fatal (B3) and prove the dashboard answers before "success" (B4) | A forced DB failure ends setup with an error and a log tail; a successful install curls `/` and `/api/auth/session` |
| 4 | Validate the address page (INS-05) and bind loopback as well as the chosen address | `localhost` and the chosen address both answer |
| 5 | Fix hostname tools (B5) and chart aggregation (B6) | A hostname run produces reply lines; a 24 h window spans 24 h |
| 6 | Make the default test run database-free (B7) and add CI running both suites, lint and types | `pytest` green with no PostgreSQL; CI required on `main` |
| 7 | Close AR1 (deleted-host write) and remove stale tracker entries | Test: delete during a flight, flushes keep succeeding |
| 8 | Implement the missing SECURITY.md controls: Host allowlist, security headers, Origin on writes, docs disabled in production, 1 s interval floor, tool concurrency cap, 2,000-row cap, audit log | Each has a failing-then-passing test; `SEC-04`, `SEC-05`, `SEC-07` automated |
| 9 | Add the missing design pieces: log date filter, host-detail status, connection indicator, `aria-live`, card layout under 768 px, loss warning | `LOG-02`, `UI-01`, `UI-05` pass; DESIGN.md checklist complete |
| 10 | Write the user guide, run the clean-VM checklist, update `ARCHITECTURE.md`/`MEMORY.md`/`README.md` and add ADR-012 for the database service | Documents match the code; the checklist in `RELEASING.md` is ticked with evidence |

## What is already solid

Worth recording so the gap list is read in proportion:

- The layered split holds: routes → services → repositories, and only `network/` calls Win32.
- ICMP through `iphlpapi.dll` is correct, including byte order, the timeout-with-status quirk and TTL
  (`network/icmp.py`), and it is measured at 500 hosts in 2.61 s.
- The state machine, scheduler spread, batch writer and event recorder are small, tested and match
  `ARCHITECTURE.md`, apart from the deleted-host edge (AR1).
- Authentication is careful: Argon2id, hashed session tokens, throttled logins, constant-time
  behaviour for a missing account.
- The database schema uses real partitions with a reusable creation function, a rollup-then-drop
  retention job and no Alembic drift.
- 281 backend test functions and 58 frontend tests exist; lint and types are clean in both stacks.
