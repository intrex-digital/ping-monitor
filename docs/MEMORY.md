# Project Memory

The current state of PingMonitor. Update it at the end of every task. Permanent decisions belong in `docs/DECISIONS.md`.

**Last updated:** 11 Dec 2026

## Current Status

Phases 1 to 9 are complete. ICMP echo works through `iphlpapi.dll`, 500 hosts fit inside the
5 second interval, the database schema exists with migrations and repositories proven against a real
PostgreSQL, the engine runs inside the API process and starts with it, and the dashboard is behind an
administrator login with hosts, import, live status, history, logs, settings and the network tools.

The application also builds into **one 41.4 MB folder whose executable serves the dashboard, the API
and the engine together**, so the installer has a single program to put in Program Files. The
installer scripts exist for the whole sequence: PostgreSQL with a generated password, the connection
string kept under machine-scope DPAPI, the service registered as `LocalService`, the firewall rule,
the shortcuts, a backup before an upgrade and a keep-data question on uninstall.

What has not been proved: the Inno Setup script has never been compiled or run, because this machine
has no Inno Setup and no administrator rights. Everything else in Phase 9 was run and checked.

Next is Phase 10 (release): the end-to-end tests, the 24-hour load run, the security and
accessibility review, clean-machine testing and the user guide.

The results of the checks that were run are in `docs/QA-REPORT.md`, including what could not be
verified on this machine.

## Completed

- PRD.md, ARCHITECTURE.md, DESIGN.md, DECISIONS.md, RULES.md, TASKS.md
- **TASK-001** Repository layout, `.gitignore`, `.gitattributes`, `.editorconfig`, README
- **TASK-002** FastAPI backend, health endpoint, pytest, ruff and mypy (strict) all passing
- **TASK-003** React, TypeScript, Vite, Tailwind CSS, ESLint, Prettier and Vitest
- **TASK-004** Design tokens, bundled Inter, and the Button, Input, Card, Badge, Dialog and Table
  components with tests
- **TASK-005** ICMP echo through `iphlpapi.dll`: `Pinger` interface, `IcmpPinger`, a fake pinger, and
  latency, timeout and error results
- **TASK-006** 500 hosts pinged concurrently, measured
- **TASK-007** Service host, PyInstaller build, WinSW configuration and install/uninstall scripts,
  installed and verified as `LocalService`
- **TASK-008** PostgreSQL 17.9 on port 15432, async SQLAlchemy engine and session factory, Alembic
- **TASK-009** All tables with `ping_results` partitioned by day, and a reusable partition function
- **TASK-010** Hosts, ping result, status event and settings repositories with integration tests
- **TASK-011** Scheduler that spreads the first round across the interval, and a DNS cache
- **TASK-012** Up, Suspect and Down state tracker
- **TASK-013** Batch writer with an outage buffer
- **TASK-014** Up and down event recording, and the engine that ties the pieces together
- **TASK-015** Hourly summaries and retention cleanup
- **TASK-016** Argon2id hashing, server-side sessions and the administrator account
- **TASK-017** Auth API, protected routes, and the login page with its session guard
- **TASK-018** Failed-login slowdown and tests that read the route list for anything unprotected
- **TASK-019** Host API with validation, and the engine reloading its hosts on every change
- **TASK-020** Application shell: sidebar and top bar with the account
- **TASK-021** Hosts screen with search, state filter, sorting, add and edit, and a confirm before
  removing
- **TASK-022** CSV and TSV parsing, the preview endpoint and the sample file
- **TASK-023** Import screen that shows every row before anything is written
- **TASK-024** Live channel: a snapshot a second, and a browser that reconnects
- **TASK-025** Dashboard with summary cards, warning state and a live table
- **TASK-026** Statistics API: TX, RX, success, loss and the latency range
- **TASK-027** Host detail with the latency chart and the outage history
- **TASK-028** Event log API and the Logs screen
- **TASK-029** Settings screen, applied to the running engine
- **TASK-030** On-demand ping, streamed over the live channel
- **TASK-031** Traceroute by rising hop limit
- **TASK-032** Tools screen with search and filters
- **TASK-033** One distributable that serves the UI, the API and the engine
- **TASK-034** DPAPI-protected connection string and the database provisioning
- **TASK-035** Installer pages for address, port and password, with the port check
- **TASK-036** Service registration, firewall rule and shortcuts
- **TASK-037** Upgrade with a backup, uninstall that asks about the data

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

## Service verification (TASK-007)

- `sc qc PingMonitor` reports `SERVICE_START_NAME : NT AUTHORITY\LocalService` and
  `START_TYPE : 2 AUTO_START` with no delay; the service is `Running` with start type `Automatic`.
- The log at `C:\ProgramData\PingMonitor\logs\service.log` shows `8.8.8.8 reply 31 ms` every five
  seconds, so `LocalService` has the ICMP access the account change risked losing.
- After a reboot the service came back on its own and kept pinging with nobody signed in.

Three install defects were found by running it for real, and all are fixed:

- WinSW 2.14.2 ignored `<serviceaccount>` and `<delayedAutoStart>`, installing `LocalSystem` with a
  delayed start. The installer now sets both with `sc.exe` and reads them back before reporting
  success.
- `sc.exe config ... password= ""` failed with `ERROR_INVALID_COMMAND_LINE` (1639) because PowerShell
  drops an empty argument.
- With the account corrected, the service started and stopped at once: `LocalService` cannot write
  under `Program Files`, so opening the log file raised and killed the process. Logs now live in
  `%ProgramData%\PingMonitor\logs` with a grant for `LocalService`, and `configure_logging` keeps the
  service running when the file cannot be opened.

Installed layout: program in `%ProgramFiles%\PingMonitor`, logs in
`%ProgramData%\PingMonitor\logs`, service registered as `PingMonitor`, uninstall keeps the data
folder on purpose.

## Database (Phase 3)

- **The development instance is portable, not a Windows service.** PostgreSQL 17.9 lives in
  `%LOCALAPPDATA%\PingMonitorDev` (`pgsql` for the binaries, `pgdata` for the data), listening on
  `127.0.0.1:15432`. It was provisioned from the EnterpriseDB binaries archive because this machine
  grants no administrator rights. Start it with `pg_ctl start` from the README; it is not started
  automatically and will not survive a reboot.
- Start it **detached** (`Start-Process postgres.exe`) rather than from a shell that will exit: a
  `pg_ctl start` run from a harness command died with the command that started it.
- Role, password and database are all `pingmonitor`; the URL comes from `PINGMONITOR_DATABASE_URL`
  and defaults to that instance. Production generates a random password in TASK-034.
- `pingmonitor_test` is a separate database for the integration tests. The test session runs the
  real migrations against it, so a broken migration fails the tests rather than passing silently.
- Schema: `hosts`, `ping_results` (partitioned by day on `sent_at`), `ping_hourly`, `status_events`,
  `users`, `sessions`, `settings`. Retention columns and hourly rollups arrive with TASK-015.
- Partition days are UTC days. `create_ping_results_partition(date)` creates one; the migration
  creates a window from yesterday to a week ahead. TASK-015 rolls that window forward.
- `alembic check` reports no drift, and `downgrade base` followed by `upgrade head` works.

## Monitor engine (Phase 4)

The engine lives in `app/monitor`. One asyncio loop dispatches the hosts the scheduler says are due,
runs each ping in a bounded thread pool, folds the result into the state tracker, and hands it to the
batch writer. Nothing on that path waits for the database.

Decisions worth knowing:

- **The scheduler removes a host when it hands it out**, so the engine must schedule it again once the
  result is in. A ping that takes the whole timeout therefore cannot be dispatched twice, and the
  engine picks the next delay from the state: two seconds while Suspect, the normal interval
  otherwise. Only Suspect is retried quickly; a host that is already Down goes back to the interval,
  which still detects recovery well inside the fifteen second target.
- **The first round is spread** across one interval, so 500 hosts do not all fire at once. Adding
  hosts later keeps the existing schedule and only spreads the newcomers.
- **The writer never blocks.** Results buffer in memory (100 000, about 1.4 hours at 500 hosts every
  five seconds); when the buffer is full the oldest are dropped and the count is logged. A failed
  flush puts the unwritten rows back, so a stopped database costs delayed writes, not lost data.
- **A resolution failure is a result**, not an exception: it is stored as an error with its reason,
  exactly as ARCHITECTURE.md describes.
- **Suspect never reaches the log.** Only a real Up to Down change opens an event. The set of hosts
  with an open outage is loaded at start up, which is what makes a restart continue an outage
  instead of opening a second one.
- **Retention summarises before it drops**, in one transaction: a day past `raw_days` is aggregated
  into `ping_hourly` and only then is its partition dropped. Hour buckets are truncated in UTC, so
  the boundaries do not depend on the server's time zone.
- `ping_results` partitions are hidden from Alembic's autogenerate by `include_name` in
  `migrations/env.py`; without it, `alembic check` reports them as tables to drop.

## Authentication (Phase 5)

- **There is one account, named `admin`, and the login form asks only for a password.** DESIGN.md
  calls the login screen a "Password form" and TASK-035 has the installer collect an administrator
  password and nothing else, so a username box would be furniture. The `users` table still stores a
  name, so adding a second account later is a schema-free change.
- **Argon2id** through `argon2-cffi`, with the library's defaults. Passwords must be at least 12
  characters, which the installer will also enforce.
- **Sessions last 12 hours** and the database stores only the SHA-256 of the token, so a copy of the
  `sessions` table cannot be replayed as a login. Changing the password ends every session.
- **The cookie** is `HttpOnly`, `SameSite=Strict` and *not* `Secure`, because version 1 is served
  over plain HTTP (ADR-010): a Secure cookie would simply not be set on the address the installer
  prints.
- **Everything under `/api` needs a session except signing in** (`/api/auth/logout` also answer
  without one, since clearing a cookie that is not there is harmless). That includes `/api/health`,
  which follows ARCHITECTURE.md literally.
- **The failed-login guard is in memory**: five failures are free, then each answer waits 1 s, 2 s,
  4 s and so on to a 30 s cap, and ten failures block the client for five minutes. It is counted per
  client address, which is the only thing a browser on a trusted network sends. A restart clears it,
  which is acceptable for one account; a persistent counter would be a separate decision.
- **The OpenAPI docs at `/api/docs` are still public.** They describe the API to anyone on the
  network. Worth a look during the security review (TASK-040).
- The API depends on an `Authenticator` protocol, not on `AuthService`, so the route tests run with
  no database and the sign-in flow could gain a second factor without touching the routes.

## Hosts and import (Phase 6)

- **The host list is fetched whole and filtered in the browser.** The PRD caps a list at 500 hosts,
  so server-side paging or search would add a round trip per keystroke and buy nothing.
- **An address is normalised before it is stored.** An IPv4 address is canonicalised and a hostname
  is lowercased, so `" 10.0.0.1 "` cannot create a second host for the same machine. Four dotted
  numbers that are not a valid IPv4 (`10.0.0.256`) are refused rather than accepted as a hostname,
  which is what a typo looks like.
- **Duplicates are a 409 with the existing host named**, because the message the person needs is
  "already monitored as core-1".
- **The engine starts in the API lifespan and reloads on every host change.** This closes the gap
  Phase 4 left: nothing had started the engine, and now the API does, so a change takes effect
  without a restart (tested end to end with a scripted pinger).
- **The import never trusts its own preview.** It re-checks for duplicates while writing, because
  another request may have added the address in between.
- **Encoding is detected** (`utf-8-sig`, then `cp1252`) and so is the delimiter (from the file
  extension or the first line), because a file saved by Excel on Windows is often Windows-1252 and
  tab separated. A header is recognised by any cell that names the address column, including aliases
  such as `ip`; without a header the columns are name, address, group, notes.
- **Uploads are capped at 2 MB**, which is far more than a 500 host file, and the sample file is
  served by the API so it cannot drift from the parser.
- **The hosts screen says "Watching" and "Paused"**, not Up and Down: it knows whether monitoring is
  on, not whether the host answers. TASK-025 adds the live state from the engine.

## Live dashboard and history (Phase 7)

- **One snapshot a second, not deltas.** Each message is the complete state of every host, so a
  dropped frame costs a second of staleness and nothing else. A subscriber that cannot keep up has
  its queue replaced rather than grown (`app/monitor/live.py`).
- **The engine publishes only when someone is watching.** The hub counts its subscribers and the
  publish loop skips the work when the count is zero.
- **Reconnect doubles from one second to thirty, and starts over once a connection opens**, so a
  blip recovers at once and a server that is down is not hammered. Tested against a stub socket.
- **Warning is computed in the browser** from `warning_latency_ms` in the settings: Up plus a latency
  above the threshold. The loss-based warning from DESIGN.md needs a window of history and is not
  applied to the live table yet.
- **The latency chart draws failures as gaps with red markers on the axis**, because a failed ping
  must never look like a latency of zero.
- **An outage that is still running is measured to now**, so the log never shows a blank duration for
  the host that is down at the moment the page is opened.
- **A password change signs every session out**, including the one that made it, so the settings
  screen sends the browser back to the login page.
- The settings are applied to the running engine immediately *and* read again at start up, so a
  restart keeps them.

## Network tools (Phase 8)

- **The ping result grew two fields**: `address` (who answered) and `status` (the raw Windows ICMP
  code). Traceroute needs both — a hop is a reply whose status is `IP_TTL_EXPIRED_TRANSIT`, and the
  address is the router that produced it. The monitor ignores both, so nothing else changed.
- **TTL is passed through `IcmpSendEcho` as `IP_OPTION_INFORMATION`**, which is the only way to make a
  router on the path answer; without it a traceroute cannot see anything but the destination.
- **Both tools stream over the same live socket as the status snapshots**, distinguished by
  `type: "tool"`. The browser keeps the last 500 tool events and shows only the run it started.
- **Limits are enforced on the server**: 1 to 20 packets, at most 30 hops, and the address is
  validated before a run starts, so a request cannot start unbounded work.
- **No shell commands**: both tools call the same `IcmpPinger` the monitor uses.
- A traceroute stops when a hop reports an error with no responder (for example `Access is denied`
  from a policy), rather than walking to hop 30 producing noise.

## The installer (Phase 9)

- **One executable serves everything.** `PingMonitor.exe` runs uvicorn, which starts the API, the
  engine and the built UI from `_MEIPASS/static`. Verified by starting the packaged build: `/` and
  `/hosts` answer with the dashboard, `/assets/*.js` with a real file, and `/api/auth/session` still
  with 401.
- **The UI owns every path outside `/api`**, so the catch-all route is registered last, and a test
  asserts that `/health` is never the API answer.
- **The connection string is protected with machine-scope DPAPI**, not user scope: the service runs as
  `LocalService`, which could not read a key written for the installing administrator.
- **The password never touches a command line.** `initdb` reads it from a temporary file, the admin
  password goes through `--set-admin-password --password-file`, and both files are deleted afterwards.
- **The packaged executable has setup modes** (`--store-database-url`, `--migrate`,
  `--set-admin-password`, `--print-database-url`), so the installer needs no Python on the target.
  `--migrate` was run against the development database as a check.
- **The service account and start type are set with `sc.exe` and read back**, because the WinSW build
  this project ships ignores the XML for both.
- **The live channel needed a WebSocket library that was never installed.** `uvicorn` was plain, with
  neither `websockets` nor `wsproto`, so the live dashboard would have failed on a real server with
  "Unsupported upgrade request". Every test passed because Starlette's `TestClient` supplies its own
  implementation. `websockets==17.4` is now pinned and in the build. Found by starting the packaged
  application, not by a test — see `docs/QA-REPORT.md`.
- **`CREATE ROLE` and `CREATE DATABASE` must be separate `psql` calls.** psql wraps one `-c` string in
  a single transaction, so `CREATE DATABASE` fails ("cannot run inside a transaction block") and takes
  the role down with it. Found by installing the product by hand; `init-database.ps1` now sends two
  statements in two calls.
- **`--migrate` reports one line instead of a traceback** when the database is not reachable, because
  the installer screen is read by a person, not a developer.
- **An upgrade dumps the database before replacing files**, and the uninstaller asks about the data.
- **The Microsoft Visual C++ runtime is bundled and installed only when it is missing.** PostgreSQL is
  built against it, and a clean Windows installation does not have it: the first attempt at running
  the installer on a virtual machine failed exactly there, with PostgreSQL refusing to start.
  `vc_redist.x64.exe` is fetched into `installer/redist/` by `build-installer.ps1`, marked `dontcopy`,
  and installed from `PrepareToInstall` — before a single file is copied — after checking
  `vcruntime140.dll`, `vcruntime140_1.dll` and `msvcp140.dll`. `init-database.ps1` repeats the check so
  a manual run fails with a sentence rather than a bare start-up error.
- **The installer compiles to `installer/output/PingMonitor-Setup.exe`, about 53 MB**, with Inno Setup
  6.7.4 extracted portably (`/PORTABLE=1`, no administrator rights needed) and PostgreSQL 17.9
  reduced to `bin`, `lib` and `share` — the `pgAdmin 4` folder alone is 690 MB and is not bundled.
  `installer/scripts/build-installer.ps1` runs the whole chain: web UI, PyInstaller, staging, compile.
  `docs/RELEASING.md` records how to build and publish it, and `docs/RELEASE-NOTES-1.0.0.md` is the
  text for users.

## Findings worth keeping

- `IPAddr` must be passed in network byte order. `to_ipaddr` uses `int.from_bytes(packed, "little")`,
  so 127.0.0.1 is `0x0100007F`. Confirmed by sending both forms: `0x0100007F` reached 127.0.0.1,
  while the plain integer `0x7F000001` reached 1.0.0.127.
- A timeout returns **zero** replies from `IcmpSendEcho` but still writes `IP_REQ_TIMED_OUT` into the
  reply buffer, so the buffer is read before `GetLastError`.
- `ICMP_ECHO_REPLY` is 40 bytes with `status` at offset 4 and `round_trip_time` at offset 8.
- WinSW 2.14.2 ignores `<serviceaccount>` and `<delayedAutoStart>` on this machine; set the account
  and start type with `sc.exe` and verify them.
- PowerShell drops an empty argument, so `password= ""` never reaches `sc.exe`; pass `'""'`.
- `LocalService` cannot write to `Program Files`; service logs belong in `ProgramData`.
- Alembic's autogenerate tries to drop the `ping_results` partitions because they are not models.
  `migrations/env.py` hides them through `include_name`.
- `.rowcount` is untyped on an async `Result`; the repositories use `RETURNING` and count the rows
  instead, which is also clearer.
- The packaged executable cannot send ICMP while it sits under the workspace folder, but the copy
  installed in `Program Files` can. This is a machine policy, not a code defect.
- `pg_ctl status` and process listing cannot see the development server from a sandboxed shell,
  because both rely on named pipes. `psql -h 127.0.0.1 -p 15432 -U pingmonitor -d pingmonitor` is the
  only reliable way to ask whether the database is up.

## Current Task

None in progress. Next: **TASK-011** (scheduler and DNS cache).

## Development Notes

- Use the 64-bit Python 3.12 interpreter. The `py` launcher defaults to a 32-bit 3.15.
- Backend dependencies are pinned in `requirements.txt` and `requirements-dev.txt`.
- Run `npm` as `npm.cmd` on a machine whose PowerShell execution policy is `Restricted`.
- Run the PowerShell scripts with `Set-ExecutionPolicy -Scope Process Bypass`.
- Vitest uses the `threads` pool instead of forked child processes.
- PyInstaller is installed in the virtual environment but not pinned in `requirements-dev.txt`.
- Integration tests skip themselves when PostgreSQL is unreachable, so a database-free machine can
  still run the suite.

## Waiting for Approval

- ADR-003 to ADR-011 are `Proposed`, not yet accepted.
- Assumed values in the PRD: 500 hosts, 5-second interval, Down after 3 failures, retention periods, one administrator, supported Windows versions.
- The Warning status in DESIGN.md is not in the PRD.

## Open Questions

- Is a browser-based interface acceptable as "desktop software" (ADR-003)?
- Is HTTP acceptable for version 1 (ADR-010)?
- Should the Warning state in DESIGN.md be added to the PRD?
- Are alerts needed in version 1? They are currently out of scope.

## Known Issues

- **The installer compiles but has never been run.** Inno Setup is not installed on the build machine,
  so it was extracted portably, and registering the service needs administrator rights. Everything
  the installer calls was tested on its own, but the install itself is unproven until it runs on a
  clean VM. The checklist is in `docs/RELEASING.md`.
- The development database is a portable instance that is not started automatically; it must be
  running before the engine or the integration tests will work. It has stopped unprompted several
  times and needed a restart.
- The frontend bundle is 752 kB because Recharts is imported eagerly; the build warns about it.
  Route-level `import()` would fix it.
- `ping_hourly` is only written by the retention job, so a host's hourly history appears a week
  after the fact rather than live. That matches ARCHITECTURE.md but is worth remembering when the
  statistics API grows.
- The failed-login guard resets on restart and counts per address, so a determined attacker on
  another machine can start again after a service restart.
- The dashboard's warning state uses latency only; the loss-based warning from DESIGN.md needs a
  window of history and is not applied to the live table.
- `npm run <script>` reports exit code 1 in this shell while the underlying tool succeeds. Check the
  tool's own output, not npm's exit code.

## Risks to Check Early

- ~~500 hosts pinged within the 5-second interval~~ — measured at 2.61 s (TASK-006).
- ~~ICMP from a service after a reboot~~ — confirmed with `LocalService` (TASK-007).
- The write rate from the engine into a partitioned table is still unmeasured; TASK-013's batch
  writer is the first thing that will exercise it.

## Next Step

Start TASK-024: the WebSocket that pushes live status and tool output to the browser, with reconnect.
