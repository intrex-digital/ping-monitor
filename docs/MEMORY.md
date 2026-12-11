# Project Memory

The current state of PingMonitor. Update it at the end of every task. Permanent decisions belong in `docs/DECISIONS.md`.

**Last updated:** 11 Dec 2026

## Current Status

Phases 1, 2 and 3 are complete. ICMP echo works through `iphlpapi.dll`, 500 hosts fit inside the
5 second interval, the service runs as `LocalService` and pings after a reboot, and the database
schema exists with migrations and repositories proven against a real PostgreSQL.

Next is Phase 4 (monitor engine), starting with TASK-011.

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

- The development database is a portable instance that is not started automatically; it must be
  running before the engine or the integration tests will work.
- Directory name resolution is not implemented, so only IPv4 literals are accepted; TASK-011 adds
  resolution with a cache.
- `ping_hourly` and the retention jobs are created but nothing writes to them yet (TASK-015).

## Risks to Check Early

- ~~500 hosts pinged within the 5-second interval~~ — measured at 2.61 s (TASK-006).
- ~~ICMP from a service after a reboot~~ — confirmed with `LocalService` (TASK-007).
- The write rate from the engine into a partitioned table is still unmeasured; TASK-013's batch
  writer is the first thing that will exercise it.

## Next Step

Start TASK-011: the scheduler that spreads pings across the interval, and the DNS cache that
resolves hostnames for five minutes.
