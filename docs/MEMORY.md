# Project Memory

The current state of PingMonitor. Update it at the end of every task. Permanent decisions belong in `docs/DECISIONS.md`.

**Last updated:** 11 Dec 2026

## Current Status

Phase 1 is complete. Phase 2 is code complete and two of its three tasks are confirmed. TASK-005 and
TASK-006 were verified with real packets and are ticked. TASK-007 is installed and working on the
development machine — it survives a reboot and pings with nobody signed in — but it was installed
running as `LocalSystem` with a delayed start, because WinSW ignored those two settings in its XML.
The install script now sets both with `sc.exe` and verifies them, so one more
`install-service.ps1` run is all that is left.

## Completed

- PRD.md, ARCHITECTURE.md, DESIGN.md, DECISIONS.md, RULES.md, TASKS.md
- **TASK-001** Repository layout, `.gitignore`, `.gitattributes`, `.editorconfig`, README
- **TASK-002** FastAPI backend, health endpoint, pytest, ruff and mypy (strict) all passing
- **TASK-003** React, TypeScript, Vite, Tailwind CSS, ESLint, Prettier and Vitest
- **TASK-004** Design tokens, bundled Inter, and the Button, Input, Card, Badge, Dialog and Table
  components with tests
- **TASK-005** ICMP echo through `iphlpapi.dll`: `Pinger` interface, `IcmpPinger`, a fake pinger, and
  latency, timeout and error results
- **TASK-006** 500 hosts pinged concurrently, measured (below)
- **TASK-007** Service host, PyInstaller build, WinSW configuration and install/uninstall scripts.
  Installed and verified on the development machine; the service account is still `LocalSystem`.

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

ICMP round trips were confirmed against real hosts: loopback 0 ms, `1.1.1.1` 2 ms, `8.8.8.8` 33 ms,
and `192.0.2.1` (RFC 5737, never answers) timed out.

## Service verification (TASK-007)

What was observed on the development machine, from `%ProgramFiles%\PingMonitor\logs\service.log`
and the System event log:

- The service installed, registered and started; it logs one line per target every 5 seconds.
- `8.8.8.8` replies in about 30 ms and an unused LAN address times out, so both result kinds appear
  in the service log as well as in the unit tests.
- The machine rebooted at 08:56:06 and the service came back on its own at 08:58:28, which is the
  reboot criterion: it pings with nobody signed in.

What is still outstanding:

- The account and start type are now correct: a reinstall reported
  `SERVICE_START_NAME : NT AUTHORITY\LocalService` and `START_TYPE : 2 AUTO_START`, with no delay.
  WinSW 2.14.2 had ignored `<serviceaccount>` and `<delayedAutoStart>`, and the installer now sets
  both with `sc.exe` and reads them back before claiming success.
- That reinstall then exposed a third defect: the service started and immediately stopped, because
  `LocalService` cannot write to `C:\Program Files`, so opening the log file raised and killed the
  process at start up. Fixed two ways: logs now live in `%ProgramData%\PingMonitor\logs` with a
  write grant for `LocalService`, and `configure_logging` keeps the service running when the log
  file cannot be opened. Both were verified: the packaged executable now survives an unwritable
  log path and reports why.
- To finish: `uninstall-service.ps1`, then `install-service.ps1` again. The script only reports
  success when the account, the start type, the running state and the first log line are all right,
  and it unregisters the service again if any of them is not.

## Environment notes

- **Executables under the workspace folder cannot send ICMP here.** At the same moment, `ping.exe`,
  the Windows Python installation and the copy installed in Program Files can send echo requests,
  while the virtual environment interpreter and the build under `installer\output` get
  `Access is denied` (Win32 5) from `IcmpSendEcho`. The sandboxed shell is restricted to low
  integrity, where nothing may send ICMP. Because a production install lives in Program Files, this
  does not affect the product; it only means `pytest -m live` cannot run from the workspace. TASK-005
  was verified by driving the module through the Windows Python installation instead.
- No administrator rights in the agent session, so installing the service and reading some system
  information is left to the project owner.

## Findings worth keeping

- `IPAddr` must be passed in network byte order. `to_ipaddr` uses `int.from_bytes(packed, "little")`,
  so 127.0.0.1 is `0x0100007F`. Confirmed by sending both forms: `0x0100007F` reached 127.0.0.1,
  while the plain integer `0x7F000001` reached 1.0.0.127.
- A timeout returns **zero** replies from `IcmpSendEcho` but still writes `IP_REQ_TIMED_OUT` into the
  reply buffer, so the buffer is read before `GetLastError`. Believing `GetLastError` alone would
  report a timeout as a generic failure.
- `ICMP_ECHO_REPLY` is 40 bytes with `status` at offset 4 and `round_trip_time` at offset 8. A test
  pins those offsets.
- WinSW 2.14.2's `<serviceaccount>` and `<delayedAutoStart>` were both ignored on this machine. Set
  the account and start type with `sc.exe` and verify them; do not trust the wrapper's XML.
- `sc.exe config <name> obj= <account> password= ""` fails from PowerShell with
  `ERROR_INVALID_COMMAND_LINE` (1639) because PowerShell drops the empty argument, leaving `password=`
  with no value. Writing `password= '""'` survives as an empty argument. Any script that passes an
  empty argument to a native tool has the same trap.
- The installer unregisters the service when a step after registration fails, because a half
  installed service otherwise blocks the next attempt.
- `LocalService` cannot write to `Program Files`. Anything a service must write, logs included,
  belongs in `ProgramData` with an explicit grant; and a service should keep running when a log file
  cannot be opened rather than dying at start up.

## Current Task

None in progress. Next: **TASK-008** (PostgreSQL, SQLAlchemy and Alembic), or one reinstall to finish
TASK-007.

## Development Notes

- Use the 64-bit Python 3.12 interpreter. The `py` launcher defaults to a 32-bit 3.15, which the
  project does not support.
- Backend dependencies are pinned in `requirements.txt` and `requirements-dev.txt`, because
  unpinned resolution backtracks for a long time against today's index.
- Run `npm` as `npm.cmd` on a machine whose PowerShell execution policy is `Restricted`.
- Run the PowerShell scripts with `Set-ExecutionPolicy -Scope Process Bypass`, or set the policy to
  `RemoteSigned` once.
- Vitest uses the `threads` pool instead of forked child processes.
- PostgreSQL is not installed on the development machine yet. TASK-008 covers it, on port 15432.
- PyInstaller is installed in the virtual environment but not pinned in `requirements-dev.txt`,
  because it is a build tool rather than a runtime dependency.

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

- The installed service is registered correctly but was stopped by the log path defect above; one
  reinstall with the rebuilt payload finishes TASK-007.
- The service host pings the targets from `PINGMONITOR_TARGETS` on an interval and nothing more; the
  real engine arrives with TASK-011.
- Directory name resolution is not implemented, so only IPv4 literals are accepted; TASK-011 adds
  resolution with a cache.

## Risks to Check Early

- ~~500 hosts pinged within the 5-second interval~~ — measured at 2.61 s (TASK-006).
- ~~ICMP from a service after a reboot~~ — confirmed on the development machine; the remaining risk
  is only whether `LocalService` keeps the same ICMP access that `LocalSystem` has, which the
  reinstall will show.

## Next Step

Reinstall the service to move it to `LocalService`, or start TASK-008 (database). TASK-008 does not
depend on the service work.
