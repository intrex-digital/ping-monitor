# Project Memory

The current state of PingMonitor. Update it at the end of every task. Permanent decisions belong in `docs/DECISIONS.md`.

**Last updated:** 18 December 2026
**Version:** 1.9.1

## Current Status

PingMonitor is a working Windows product: an installer, two services, a private PostgreSQL, an
administrator login, host management and import, a live dashboard, history, an up/down log, network
tools, settings and a hardened HTTP edge. Phases 1–9 are complete.

The 1.1.0 pass closed the release blockers recorded in `docs/GAP-ANALYSIS.md`: the uninstaller script
was syntactically broken, the pre-upgrade backup could not authenticate, installer failures still
ended in a success dialog, a specific listen address broke `localhost`, hostnames did not work in the
network tools, and the 24-hour/7-day charts showed only the newest few minutes. It also added the
`SECURITY.md` controls that were missing, CI, and the tests that prove each fix.

**Release state:** `v1.9.1` is prepared with `PingMonitor-Setup.exe`
(79,266,135 bytes, SHA-256
`57B2F92D3CF32358590BE04F98B7238CB0F3F2E0BA65A79B46522DCCF6191B10`). It fixes the `v1.9.0` installer
bug where Windows PowerShell's `{ $true }` scriptblock delegate in `Wait-DashboardReady` threw
`PSInvalidOperationException` on .NET IO threads when probing `https://127.0.0.1:<port>/healthz`,
stops `PingMonitor` before uninstalling on failed setup so service logs are not left locked, and
prefers `install-service.ps1.output.log` in setup error dialogs. It includes the `v1.9.0` interactive
topbar service on/off toggle button (`AdminTopBar`, ADR-049) and **HTTPS by default** (`PINGMONITOR_TLS=1`,
auto-generating 2048-bit RSA `cert.pem`/`key.pem` via Windows `.NET` CNG under `%ProgramData%\PingMonitor\certs`,
plus `Secure` cookies and HSTS, ADR-048), building on `v1.8.1` lookup settings UI and `v1.8.0`
Phase 15 network lookup tools (`PINGMONITOR_EXTERNAL_LOOKUPS=0` air-gapped default preserved).
The installed product may still be older until upgraded. The 24-hour soak/v2 cutover remain pending.
Earlier releases are superseded.

### Network lookup tools: Phase 15 complete (`v1.8.0`)

TASK-081…090 (`LOOKUP-TOOLS.md`, ADR-039…047) are implemented, tested and integrated for `v1.8.0`:
- **TASK-086** Port Scanner: `PortScanRunner` and `POST /api/tools/port-scan` with preset (`common`, `web`, `mail`) or bounded port list (≤100 ports), local-scope default, `422` remote guard, and per-port result table on `/tools`.
- **TASK-087** IP Lookup: `network/lookup/rdap.py` (IANA bootstrap + bundled snapshot + port-43 fallback), `network/lookup/geolocation.py` (local classification + dependency-free binary-search reader + `scripts/build_geoip_data.py`), `IpLookupRunner`, and `POST /api/tools/ip-lookup`.
- **TASK-088** Domain Whois: `lookup_domain_rdap` (IANA `dns.json` bootstrap + port-43 fallback, explicit `redacted` registrant handling), `DomainWhoisRunner`, and `POST /api/tools/domain-whois`.
- **TASK-089** BGP Information: `network/lookup/bgp.py` (RouteViews JSON `af=4|6` with bounded single 429 retry, RDAP ASN info/Whois, validated external `bgp.he.net` links), `BgpInfoRunner`, `POST /api/tools/bgp-info`, and eight-view selector in `ToolsPage.tsx`.
- **TASK-090** Final integration: `GET /api/tools/status` explicit enabled/disabled status and attribution, structured tables in `ToolResults.tsx`, `ATTRIBUTION.txt`, `RELEASE-NOTES-1.8.0.md`, and `QA-REPORT-1.8.0.md`. Backend: 508 passed (112 integration skipped, 3 live deselected); frontend: 19 files / 73 tests passed.

TASK-085 is complete: `network/lookup/sntp.py` sends one bounded 48-byte SNTP request to the operator's
configured server, validates mode/version/leap/stratum and the echoed transmit timestamp, and computes
offset and delay from the four NTP timestamps. It is read-only — a test asserts that no clock-setting
API appears in the module. `POST /api/tools/sntp-lookup` streams the result and a read-only SNTP panel
sits on `/tools`. 21 new backend tests and one frontend test pass; full suite 485 passed, frontend 69
passed, lint and types clean. A local server keeps the query off the internet; otherwise the master
`PINGMONITOR_EXTERNAL_LOOKUPS=1` flag is needed.

TASK-084 is complete: `network/lookup/dns_rr.py` builds MX queries itself (no `nslookup.exe`), validates
ID/question/RCODE, follows DNS name compression with a jump cap, retries truncated UDP replies over TCP
and caps answers at 20. `services/lookup_tools.py` adds `MxLookupRunner` with a TTL cache keyed by
domain and resolver; `POST /api/tools/mx-lookup` streams records, resolver, timing and errors, with an
MX panel on `/tools`. 19 new backend tests and one frontend test pass; full suite 464 passed, frontend
68 passed, lint and types clean. An operator-configured local resolver keeps the lookup off the
internet; otherwise it needs `PINGMONITOR_EXTERNAL_LOOKUPS=1`.

TASK-083 is complete: `scripts/build_oui_data.py` fetches the three IEEE registries at build time and
writes `backend/app/data/oui.tsv` (54,817 assignments, 1.83 MB) plus source URLs and SHA-256 in
`oui.meta.json`. `build-app.ps1` refreshes the bundle and adds `app/data` to PyInstaller; an offline
build keeps the checked-in file. `network/lookup/oui.py` does longest-prefix matching across MA-L/MA-M/
MA-S and labels locally administered addresses. `POST /api/tools/mac-lookup` streams results over the
live channel, with a MAC Lookup panel on `/tools`. 22 new backend tests and one frontend test pass;
full suite 445 passed, frontend 67 passed, lint and types clean.

TASK-082 is complete: `backend/app/network/lookup/` holds validators, bounded HTTP/port-43/UDP clients
with response caps, shared result types and a process-local TTL cache; `backend/app/services/lookups.py`
holds the source policy, rate limiter and audit helper; flags are in `core/config.py`. 82 new unit tests
pass; the full suite is 423 passed / 112 skipped, and Ruff and mypy are clean on the changed files.
No API routes, tool runners or application wiring were added — those are TASK-083…090.

TASK-081 is complete: `LOOKUP-TOOLS.md` records deep research on RDAP/WHOIS, geolocation sources, IEEE
OUI registries, DNS MX, SNTP, TCP port scanning and the HE.net/RouteViews BGP data landscape. ADR-039…047
are recorded as **Proposed**. PRD, ARCHITECTURE, DESIGN, SECURITY, TEST_PLAN and TASKS were updated in
the same change. No code, schema or installer data changed; external lookups default to off
(`PINGMONITOR_EXTERNAL_LOOKUPS=0`) so the no-internet install remains valid. ADR-046 reverses the PRD's
"BGP looking-glass integration" non-goal and awaits owner approval, as does the GeoLite2/DB-IP choice and
any new Python reader dependency. Phase 15 tasks TASK-082…090 are queued in dependency order.

### Path diagnostics: ICMP MTR, PMTUD and TCP timing implemented

Migration `0004` adds `trace_runs`, `trace_hops` and `diagnostic_jobs`. `PathEngine` runs ICMP MTR
with per-hop loss/RTT/jitter, a probable-control-plane-rate-limit flag, path hashes, PMTUD DF sweeps,
TCP SYN-to-SYN-ACK timing and best-effort reverse DNS/ASN. `PathDiagnosticsService` persists jobs,
enforces per-target/per-worker limits and 15 s/30 s deadlines. Tools has a Path diagnostics panel.
UDP/TCP hop discovery is an explicit capability error on the local ICMP worker.

TASK-075 is in progress: ADR-030 defines a persisted 10-minute auto-trace cooldown, active-job
deduplication and upstream/maintenance suppression, with `triggered_by`/`incident_id` linkage.
ADR-031 replaces the stepped PMTUD sweep with a ≤10-probe binary/step search, endpoint verification
and explicit clear/path-mtu-found/blackhole/unreachable classification (IPv4 28-byte overhead;
IPv6 explicitly rejected for now). The cooldown service and MTU search are implemented; wiring the
callback into the live v2 evaluator and route-change annotations remain.

TASK-076 is implemented: silent ICMP traces attach bounded TCP/DNS fallback evidence; PMTUD compares
DF with non-DF and classifies `icmp-filtered`; profile/overrides live in
`targets.auto_trace_profile`/`alert_overrides_json` (migration 0006), are applied by the evaluator,
and are editable in the target form. Manual noisy-link/upstream-outage field simulation remains.

### Incident lifecycle: implemented core

Migration `0007` adds dedup/group/parent, acknowledgement, escalation timers, recovery summary and the
`notification_outbox`. The evaluator now updates one open incident per dedup key, links suppressed
children to the upstream incident and enqueues channel/urgency payloads. Acknowledgement pauses
escalation; the service advances tiers and writes outbox rows. Notification transport adapters,
on-call rotations and the group parent view remain later stages.

### Version 2: tooling and APIs landed; 24h soak/cutover pending

`docs/PROBE-TELEMETRY-AND-ALERTING.md` defines immutable `probe_samples`, 1-minute/1-hour rollups,
`target_states`, workers/leases, durable alert hysteresis, incidents, maintenance/dependencies and
tiered retention. ADR-019…025 record the decisions; the PRD, architecture, security, design, test plan,
README and task list point at it.

**TASK-063 is done:** migration `0002` adds all v2 tables, partition helpers and initial partitions,
seed worker 1 and the six starter rules. **TASK-064 is done:** `--backfill-v2` copies legacy data with
a write-freeze window and count/checksum verification. **TASK-065 is done:** `ProbeScheduler` provides
per-target intervals and deterministic 8% jitter; `LocalProbeWorker` dispatches with bounded concurrency,
takes per-target leases with a per-probe TTL and hands results to a callback; `LeaseManager`/
`ProbeLeaseRepository` implement lease contention and expiry. **TASK-066 is done:** `ProbeExecutor`
resolves names with DNS timing and dispatches ICMP, TCP-connect or bounded strict-reply UDP using the
target's protocol-specific timeout. **TASK-067 is done:** `IngestionWriter`/`IngestionService` insert
idempotently, and `RollupBuilder` recomputes exact 1m/1h p95/p99, jitter and loss streaks; late samples
update the minute and an open hour, while migration `0003`'s `sealed_at` freezes a closed hour.
**TASK-068 is done:** `AlertEvaluator` maintains durable rule timers, enforces minimum samples,
suppresses by maintenance/dependency, coalesces/resolves incidents, and updates target health and flap
counts. **TASK-069 is done:** `/api/targets` (CRUD, state/samples/series), `/api/workers`, alert
rules/incidents, Targets/Alerts console pages with advanced target fields and raw/rollup detail, and
Degraded/Unknown public states. **TASK-070 tooling is in:** `--maintenance-v2`, `--shadow-compare`,
guarded `--retire-legacy`, and the 500-target load harness. The 24-hour soak and live writer cutover
remain; the worker/evaluator are not started by the service and the legacy writer is authoritative.

### 1.1.6: top bar and page width

The top bar shows only the **PingMonitor** brand; the page name beside it was removed and the active
section link identifies the page. The public variant now shows only **Go to Console** (no section
links). Settings and Tools use the full page width again.

### 1.1.5: public landing, Settings page, shared top bar

`/` is the public read-only status page; **Go to Console** opens `/console` and asks for the password
when needed. `/view` redirects to `/`. Settings is a full page at `/settings` (like Logs), Tools is
`/tools`, and every page — including sign-in — shares one top bar linking Public, Console, Logs,
Settings and Tools. The public page polls `/api/view`; only the session pages open the live WebSocket.
Settings and Tools are capped at a readable width, while the grid still uses the full width.

### 1.1.4: the single-page console

The sidebar is gone. `/` is the console: one top bar (Logs, Public view, Settings, Tools, account,
Sign out), a search field, four full-width actions and the numbered grid. Add/Edit, Import, Settings,
Tools and host detail are centred dialogs with a close X and a 90% height cap. `/logs` is the one
separate management page. `/view` is a public, read-only page fed by the unauthenticated
`GET /api/view`; it returns only description, host, state, latency and loss, and every management API
still requires a session. The table has a 1040 px floor and scrolls below that, becoming cards under
768 px; the toolbar is a 2 × 2 grid on a phone.

### 1.1.3: the reference dashboard grid

The dashboard and Hosts screen now share a numbered grid: Description, Host, Status, Latency, Sent,
Received, Loss %, Last 10M Sent/Received/Loss %, Status Duration, Time and Delete/Reset (Edit on
Hosts). Both screens have search plus Add Host, Import, Export and Reset All Ping Stats. Export returns
the grid as CSV; reset deletes stored results and hourly summaries but keeps hosts and the outage log.
The state tracker keeps totals, a ten-minute window and when the displayed state began, and the live
payload carries the matching fields. The reference teal `#3F7F8C` is the primary accent (hover
`#336A75`, 6.07:1). Upgrading no longer fails because the port check sees the running service's own
port.

### 1.1.2: the installer completed

Three defects were found by installing on the real machine, each visible only in the captured log:

1. `$application` was never defined, so the role was created as `LOGIN`, the database with shifted
   arguments, and the saved URL had no username — hence "password authentication failed for user
   hsjob". Fixed by using the `ApplicationName` parameter everywhere and verifying both names.
2. Alembic logs to stderr, and PowerShell 5.1 with `ErrorActionPreference = Stop` treats native stderr
   as a terminating error; the migration succeeded but the script aborted. The application is now run
   with redirected streams and its exit code checked.
3. A recursive `icacls /inheritance:r` over open log files emptied their access lists, which is why
   the dialog said the log could not be read. The inheritance change now applies to the folder only,
   then the grants recursively; the service account is granted the config file explicitly.

The statistics query also never compiled (`func.make_interval(secs=...)`), so every chart returned
500; it is a testable statement now. `--version` works for a standard user because the ASGI app is
built lazily and the version lives in `app/version.py`.

What is still unproven: the installer has been **compiled** (74.6 MB) but not **run** on a clean
Windows VM from this machine, the 24-hour 500-host soak has not been run, and the UI has no
browser-driven end-to-end suite. See `docs/QA-REPORT-1.1.1.md`.

### 1.1.1: the database step

Setup still stopped at the database step on a real machine after 1.1.0. The cause was structural:
`initdb` ran as the elevated administrator, while `postgres.exe` runs as `NT AUTHORITY\LocalService`.
PostgreSQL documents that the cluster must be created by the account that runs the server, and the
1.0.x dialog pointed at `postgres.log`, which WinSW never writes, so the failure explained nothing.

1.1.1 creates the cluster as `LocalService` through a one-shot Scheduled Task, repairs a data directory
left by an older version by giving it to `LocalService`, falls back to `initdb` as the administrator if
a task cannot be created, and reports the WinSW service log and the `initdb` output in the dialog. The
service account is verified by SID, so a localised Windows no longer fails the check. This is ADR-015.
The cluster, port, configuration and start were rehearsed as a non-administrator account on this
machine; the service registration path still needs the clean-VM run.

## Completed

- **TASK-052** Create the PostgreSQL cluster as `LocalService`, repair an older data directory, and
  show the WinSW/initdb logs when the database will not start.
- **TASK-053** Fix the installer defects that stopped real installations: the unset role variable, the
  migration stderr abort, and the ACL change that emptied open log files. *Done and verified by
  installing on this machine.*
- **TASK-054** Fix the statistics chart query and make `--version` work for a standard user. *Done,
  with a compiling test and an end-to-end run.*
- **TASK-001 to TASK-037** — see the 1.0.0 history in git. Everything up to and including the
  installer, verified by automated suites and a hand installation.
- **TASK-038** — end-to-end API/WebSocket walk-through (`backend/scripts/qa_smoke.py`), now run by CI
  against PostgreSQL. A browser-driven Playwright suite is still missing.
- **TASK-040 (partial)** — the `SECURITY.md` HTTP controls, audit logging, upload limits, tool limits
  and the secret-file cleanup are implemented and tested. An independent accessibility audit has not
  been done.
- **TASK-042 (partial)** — `docs/USER-GUIDE.md` is written and every PRD success criterion is walked
  there; criterion 9 (monitoring after a reboot) still needs the clean-VM run.

### 1.1.0 hardening (all verified by a test)

- Installer: `uninstall-service.ps1` no longer contains a stray ` = 'name'` statement (PowerShell
  parsed it as a command and died at run time — the 1.0.1/1.0.2 uninstallers never removed a service).
  `build-installer.ps1` now parses every script and rejects a statement that starts with an operator.
- Installer: the upgrade backup goes through `PingMonitor.exe --backup-database`, which takes the
  password from the DPAPI configuration and passes it to `pg_dump` through the child environment. The
  old path called `pg_dump` with no password against `scram-sha-256`, so every upgrade failed.
- Installer: a failed database, password or service step now shows the log tail, removes the services
  it had registered, and raises, so Inno rolls the files back. Failures are no longer reported as
  success.
- Installer: the address page validates that the address is IPv4 and belongs to the machine; the
  process also binds `127.0.0.1` when a specific address is chosen, so shortcuts work.
- Installer: PostgreSQL chooses 15432 or the next free port; the config folder is restricted; the
  plaintext `application-password.txt` is gone (and is deleted from an older install); the services
  are stopped before files are replaced; a loopback-only dashboard gets no firewall rule; the
  `install-service.ps1` duplicate shortcut is suppressed; uninstall keeps data unless **No** is
  chosen explicitly.
- Backend: `/healthz` (loopback only) reports database and engine readiness; `install-service.ps1`
  waits for `ready` before declaring success.
- Backend: `Host`/`Origin` guard and security headers; `/api/docs` off unless `PINGMONITOR_ENABLE_DOCS`
  is set; unknown `/api/*` answers JSON 404.
- Backend: ping interval and retry floor of 1 second; upload row limit 2,000 and column lengths; at
  most four tool runs; audit records for login, logout, password, host and import changes and tools.
- Backend: a deleted host's in-flight result is dropped (engine) and filtered (persister), so the
  writer cannot retry a foreign-key failure forever.
- Backend: if the database is not up at start up, the dashboard still starts and the engine retries
  every 5 seconds; `/healthz` reports `degraded`.
- Backend: the service log rotates (10 MB x 5); the chart is aggregated into 300 buckets over the whole
  window; hostnames are resolved before a tool run; the tracker keeps a five-minute loss window.
- Frontend: one shared live socket with a top-bar connection indicator; loss-based warning; host
  detail shows live state; Logs has a date-range filter; Up/Down changes are announced through an
  `aria-live` region; tables become cards below 768 px; success messages clear after 4 s; a 401 or a
  policy-closed socket sends the visitor to the login page.
- CI: `.github/workflows/ci.yml` runs backend lint/types/tests against PostgreSQL, frontend
  format/lint/types/tests/build, an end-to-end HTTP+WebSocket smoke run, and an advisory dependency
  audit.

## Measured performance (TASK-006)

Measured with `python -m scripts.benchmark_ping` on the development machine, 490 of 500 targets
silent so every ping waited for its timeout, which is the slowest case. A 5 second interval is the
target.

| Hosts | Workers | Timeout | Wall | CPU | Peak threads | Peak memory | Result |
|---|---|---|---|---|---|---|---|
| 500 | 256 | 1000 ms | **2.61 s** | 0.66 s | 257 | 32.5 MB | 10 replies, 490 timeouts |
| 500 | 128 | 1000 ms | **4.10 s** | 0.70 s | 129 | 28.1 MB | 10 replies, 490 timeouts |

Both fit inside the interval. The default of 256 workers is what ARCHITECTURE.md specifies and
leaves headroom; 128 is close to the limit and should not be lowered further.

This measures the pinger, not the whole product with writes and retention; the 24-hour soak
(TASK-039) is still open.

## Installer state (1.1.0)

- `installer/output/PingMonitor-Setup.exe` **compiles** with Inno Setup 6.7.4 (portable extraction),
  **74.6 MB**, including PostgreSQL `bin`/`lib`/`share`, the WinSW wrapper and
  `vc_redist.x64.exe` (14.44.35211).
- The compile proves the Pascal script and the embedded `.ps1` files are syntactically valid; it does
  not prove the install. The clean-VM checklist in `docs/RELEASING.md` is still the gate.
- The release chain must be run with Windows PowerShell 5.1 or PowerShell 7. `$PSScriptRoot` is empty
  while parameter defaults bind in 5.1, so the build scripts fill their paths in the body.
- Uninstall removes `PingMonitor`, then `PingMonitorDatabase` (dependency order), waits for each to
  disappear, removes the firewall rule, and keeps `%ProgramData%` unless the user chooses **No**.

## Database (Phase 3)

- **The development instance is portable, not a Windows service.** PostgreSQL 17.9 lives in
  `%LOCALAPPDATA%\PingMonitorDev` (`pgsql` for the binaries, `pgdata` for the data), listening on
  `127.0.0.1:15432`. Start it with `pg_ctl start` from the README; it is not started automatically.
- Role, password and database are all `pingmonitor`; the URL comes from `PINGMONITOR_DATABASE_URL`
  and defaults to that instance.
- `pingmonitor_test` is a separate database for the integration tests. The session fixture runs the
  real migrations against it, so a broken migration fails the tests.
- Schema: `hosts`, `ping_results` (partitioned by day on `sent_at`), `ping_hourly`, `status_events`,
  `users`, `sessions`, `settings`.
- Partition days are UTC days. `create_ping_results_partition(date)` creates one; retention rolls the
  window forward, summarises a day into `ping_hourly`, then drops its partition.
- `alembic check` reports no drift, and `downgrade base` followed by `upgrade head` works.
- `ping_hourly` is write-only for now: retained for future reporting, not read by the API.

## Monitor engine (Phase 4)

The engine lives in `app/monitor`. One asyncio loop dispatches the hosts the scheduler says are due,
runs each ping in a bounded thread pool, folds the result into the state tracker, and hands it to the
batch writer. Nothing on that path waits for the database.

Decisions worth knowing:

- **The scheduler removes a host when it hands it out**, so the engine must schedule it again once the
  result is in. A ping that takes the whole timeout cannot be dispatched twice.
- **The first round is spread** across one interval, so 500 hosts do not all fire at once.
- **The writer never blocks.** Results buffer in memory (100 000); when the buffer is full the oldest
  are dropped and the count is logged. A failed flush puts the unwritten rows back.
- **A resolution failure is a result**, not an exception.
- **Suspect never reaches the log.** Only a real Up to Down change opens an event; the set of open
  outages is loaded at start up.
- **A host deleted while its ping is in flight cannot poison the writer**: the engine drops the result
  and the persister filters the batch against the hosts that exist.
- **The tracker keeps a five-minute window** of (time, replied) per host for the loss warning.
- **Startup is resilient**: if the database is not ready, `EngineRunner` retries in the background
  while the dashboard serves, and `/healthz` reports `degraded`.

## Authentication (Phase 5)

- One account named `admin`; the login form asks only for a password.
- Argon2id through `argon2-cffi`; passwords are at least 12 characters.
- Sessions last 12 hours; the database stores only the SHA-256 of the token, so a copy of `sessions`
  cannot be replayed. Changing the password ends every session.
- The cookie is `HttpOnly`, `SameSite=Strict` and not `Secure` (plain HTTP, ADR-010).
- Everything under `/api` needs a session except signing in; `/healthz` is the deliberate loopback
  exception (ADR-013).
- The failed-login guard is in memory: five free attempts, then exponential delays to 30 s, ten
  failures block for five minutes. A restart clears it.
- Every login, failure, block, logout and password change is audited.

## Hosts and import (Phase 6)

- The host list is fetched whole and filtered in the browser; the PRD caps it at 500.
- An address is normalised before storage; four dotted numbers that are not a valid IPv4 are refused
  as a typo, not accepted as a hostname.
- Duplicates are a 409 naming the existing host.
- The engine reloads on every host change.
- Import re-checks duplicates while writing, detects encoding (`utf-8-sig`, then `cp1252`) and
  delimiter, caps the file at 2 MB and 2,000 rows, and rejects over-long name/group/notes per row with
  a reason.

## Live dashboard and history (Phase 7)

- **One snapshot a second**, complete, not deltas. A subscriber that cannot keep up has its queue
  replaced rather than grown.
- **One socket for the whole app**, in `LiveProvider`; the dashboard, tools, host detail and the top-bar
  indicator share it.
- **Reconnect doubles from one second to thirty**, and starts over once a connection opens.
- **Warning is latency or loss**, from `warning_latency_ms` and `warning_loss_percent`; the loss comes
  from the engine's five-minute window. Down takes priority.
- **The latency chart buckets the window** into at most 300 points, so 24 h and 7 d cover the window.
- An outage still running is measured to now.
- Up/Down transitions are announced once, through an `aria-live` region.
- A 401 or a policy-closed socket triggers `SessionExpiryGuard`, which clears the query cache and
  navigates to the login page.

## Network tools (Phase 8)

- The ping result carries `address` and `status`; traceroute needs both.
- TTL is passed through `IcmpSendEcho` as `IP_OPTION_INFORMATION`.
- Both tools stream over the live socket with `type: "tool"`; the browser keeps the last 500 events.
- Limits are server-side: 1–20 packets, 30 hops, four concurrent runs; the address is validated and a
  hostname is resolved through the DNS cache before the run starts.
- No shell commands.

## Findings worth keeping

- `IPAddr` must be passed in network byte order. `to_ipaddr` uses `int.from_bytes(packed, "little")`.
- A timeout returns **zero** replies but still writes `IP_REQ_TIMED_OUT` into the reply buffer.
- `ICMP_ECHO_REPLY` is 40 bytes with `status` at offset 4 and `round_trip_time` at offset 8.
- WinSW 2.14.2 ignores `<serviceaccount>` and `<delayedAutoStart>`; set the account and start type with
  `sc.exe` and read them back.
- PowerShell drops an empty argument, so `password= ""` never reaches `sc.exe`; pass `'""'`.
- `LocalService` cannot write to `Program Files`; logs belong in `ProgramData`.
- Alembic's autogenerate tries to drop the `ping_results` partitions; `migrations/env.py` hides them.
- `.rowcount` is untyped on an async `Result`; repositories use `RETURNING` and count rows.
- PowerShell parses a line beginning ` = 'x'` as a command named `=`; it is not a parse error and only
  fails at run time. The build script now checks the AST for it.
- The packaged executable cannot send ICMP while it sits under the workspace folder, but the installed
  copy can. This is a machine policy, not a code defect.
- `pg_ctl status` and process listing cannot see the development server from a sandboxed shell, because
  both rely on named pipes. `psql -h 127.0.0.1 -p 15432 -U pingmonitor -d pingmonitor` is reliable.
- `$PSScriptRoot` is empty while parameter defaults are bound in Windows PowerShell 5.1.
- PowerShell 5.1 turns a native program's stderr into a terminating error when
  `ErrorActionPreference` is `Stop`; run such programs with redirected streams and check the exit code.
- An unset `$variable` is silent in PowerShell and can corrupt a SQL command and a connection URL.
  The installer now uses the named parameter and verifies the created role and database.
- `icacls /inheritance:r ... /T` can empty the access list of a file that is open; change inheritance
  on the folder, then grant recursively.
- SQLAlchemy's `func` does not accept keyword arguments for PostgreSQL functions that use named
  parameters; pass `make_interval` parts positionally.
- PostgreSQL must be initialised by the account that runs the server. On Windows an elevated installer
  is the wrong account even when the data directory's ACL grants the service account.
- `Add-Content -Encoding utf8` appends without a BOM when the file already exists; the port and
  listen-address lines are valid in `postgresql.conf`.
- A path with spaces passed through `Start-Process -ArgumentList` is split unless it is quoted; WinSW
  keeps the quotes from `<arguments>`.

## Current Task

TASK-086 (Port Scanner) is complete and uncommitted; the next task is TASK-087 (GeoLite2 vs DB-IP, RouteViews guest rate, Port Scanner local-default).

TASK-085 (SNTP Lookup) is complete and uncommitted; the next task is TASK-086 (Port Scanner).
The 1.1.0 hardening pass is complete; the remaining release gates are the clean-VM run, the 24-hour soak
and a browser-driven end-to-end suite.

## Development Notes

- Use the 64-bit Python 3.12 interpreter. The `py` launcher defaults to a 32-bit 3.15.
- Backend dependencies are pinned in `requirements.txt` and `requirements-dev.txt`.
- Run `npm` as `npm.cmd` on a machine whose PowerShell execution policy is `Restricted`.
- Run the PowerShell scripts with `Set-ExecutionPolicy -Scope Process Bypass`.
- The backend test suite is hermetic (no PostgreSQL), and CI also runs it with one. `test_credentials`
  skips off Windows because DPAPI is a Windows API.
- `npx.cmd` reports a non-zero exit code in this shell while the tool itself succeeds; read the tool's
  output.

## Waiting for Approval

- ADR-003 to ADR-005 and ADR-007 to ADR-011 are accepted by delivery; ADR-012 to ADR-014 record the
  changes made during 1.1.0 and should be confirmed by the owner.
- Assumed values in the PRD: 500 hosts, 5-second interval, Down after 3 failures, retention periods,
  one administrator, supported Windows versions.

## Open Questions

- Is HTTP acceptable for version 1 (ADR-010)? It remains the largest known security limit.
- The Warning state is now in the PRD, the design and the code.
- Are alerts needed in version 1? Still out of scope.

## Known Issues

- **The installer has now completed on this machine**, not only on a clean VM. Both services run as
  `LocalService` with automatic start, `/healthz` is ready, and the smoke suite passes 16/16.
- An in-place upgrade from 1.1.2 to 1.1.3 preserved both hosts and their history.
- Still unverified: a clean Windows VM, a reboot with nobody signed in, an upgrade over 1.0.x, a
  second physical machine reaching the dashboard, the 24-hour soak, and a browser-driven UI suite.
- **The database step is the only part of the installer with a history of failing on real machines.**
  1.1.2 fixes the three causes found in the logs; if a future failure appears, the dialog now shows the
  actual PostgreSQL or service log and the files are copied to `%ProgramData%\PingMonitor\logs`.
- The UI has no Playwright suite. `qa_smoke.py` covers the API and WebSocket, not the rendered screens.
- **Version 2 tooling exists; the runtime is not wired and the soak is pending.** Migration
  `0002`/`0003`, backfill, probes, ingestion/rollups, evaluator, APIs/UI, maintenance/shadow/retirement
  commands and the load harness are tested, but the service still runs the v1 engine. Run the 24-hour
  500-target soak before claiming capacity.
- `/view` is public by design: anyone who can reach the HTTP port sees the monitored hostnames and
  their state. Do not expose the port beyond a trusted network (ADR-018).
- The 24-hour 500-host soak has not been run.
- The UI bundle is a single 757 kB chunk because Recharts is imported eagerly.
- `ping_hourly` is not exposed; the API's longest statistics window is 7 days.
- The failed-login guard is in memory, per address, and resets on restart.
- The executable is unsigned; SmartScreen warns.
- Dependency audits run in CI but are advisory until the baseline is triaged.

## Risks to Check Early

- ~~500 hosts pinged within the 5-second interval~~ — measured at 2.61 s (TASK-006).
- ~~ICMP from a service after a reboot~~ — confirmed with `LocalService` (TASK-007).
- ~~The uninstaller never worked~~ — fixed and parse-checked in 1.1.0.
- ~~Upgrades could not back up~~ — fixed in 1.1.0.
- The clean-VM install is the remaining release risk.

## Next Step

First, get owner approval on the Phase 15 proposal: ADR-046's reversal of the BGP looking-glass non-goal,
external lookups being off by default, the geolocation source choice, bundled data/dependency approval,
the Port Scanner's local-only default and the RouteViews guest rate. Then implement one task at a time
from TASK-082 (shared lookup infrastructure) before any individual tool.

The existing release gates are unchanged: run the `docs/RELEASING.md` checklist on a clean Windows VM —
install, sign in, add a host from another machine, reboot, upgrade from 1.0.2, then uninstall both ways.
Then run the 24-hour soak and the v2 backfill/shadow/cutover sequence.

For version 2, run `PingMonitor.exe --migrate` then `PingMonitor.exe --backfill-v2` against a copy of a
1.1.x database and confirm the checksum report. Then run the 24-hour 500-target soak with
`python scripts/load_test_v2.py --targets 500 --duration-hours 24 --speed 1`, review
`--shadow-compare`, and only then enable `PINGMONITOR_V2_RUNTIME=1` for `--retire-legacy`.
