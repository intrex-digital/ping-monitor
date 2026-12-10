# Project Memory

The current state of PingMonitor. Update it at the end of every task. Permanent decisions belong in `docs/DECISIONS.md`.

**Last updated:** 11 Dec 2026

## Current Status

Phase 1 is complete. Phase 2 is code complete: ICMP echo works through `iphlpapi.dll`, 500 hosts are
measured inside the 5 second interval, and the service host builds and runs. Two of the three
Phase 2 "done" checks are confirmed (TASK-005 and TASK-006). TASK-007 still needs an administrator
to register the service and a reboot to prove it pings with nobody signed in.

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
  Registration and the reboot check are outstanding.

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

## Blocked verification

These are environment limits, not code defects. They are recorded so the next session does not
rediscover them.

- **ICMP is refused for some executables on this machine.** At the same moment, `ping.exe` and the
  Windows Python installation can send echo requests, while the project's virtual environment
  interpreter and the PyInstaller build get `Access is denied` (Win32 error 5) from `IcmpSendEcho`.
  The sandboxed shell is additionally restricted to low integrity, where nothing may send ICMP.
  Consequence: `pytest -m live` cannot run here. TASK-005 was therefore verified with the Windows
  Python installation instead.
- **No administrator rights in this session**, so `install-service.ps1` cannot register the service.
  The script's `#Requires -RunAsAdministrator` guard was confirmed to refuse cleanly.
- **No reboot**, so TASK-007's actual criterion (it pings after a reboot with nobody signed in) is
  untested. Run `installer/scripts/install-service.ps1` as an administrator, reboot, then read
  `%ProgramFiles%\PingMonitor\logs\service.log`.

## Findings worth keeping

- `IPAddr` must be passed in network byte order. `to_ipaddr` uses `int.from_bytes(packed, "little")`,
  so 127.0.0.1 is `0x0100007F`. Confirmed by sending both forms: `0x0100007F` reached 127.0.0.1,
  while the plain integer `0x7F000001` reached 1.0.0.127.
- A timeout returns **zero** replies from `IcmpSendEcho` but still writes `IP_REQ_TIMED_OUT` into the
  reply buffer, so the buffer is read before `GetLastError`. Believing `GetLastError` alone would
  report a timeout as a generic failure.
- `ICMP_ECHO_REPLY` is 40 bytes with `status` at offset 4 and `round_trip_time` at offset 8. A test
  pins those offsets.

## Current Task

None in progress. Next: **TASK-008** (PostgreSQL, SQLAlchemy and Alembic), or finish the TASK-007
checks from an administrator account.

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
- PyInstaller is pinned only by the virtual environment, not in `requirements-dev.txt`, because it is
  a build tool rather than a runtime dependency.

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

- TASK-007's service registration and reboot check are outstanding.
- The service host pings the targets from `PINGMONITOR_TARGETS` on an interval and nothing more; the
  real engine arrives with TASK-011.
- Directory name resolution is not implemented, so only IPv4 literals are accepted; TASK-011 adds
  resolution with a cache.

## Risks to Check Early

- ~~500 hosts pinged within the 5-second interval~~ — measured at 2.61 s (TASK-006).
- ICMP from a service running as `LocalService` after a reboot (TASK-007) is still unproven, and the
  development machine's policy already refuses ICMP for some executables.

## Next Step

Either run the TASK-007 checks as an administrator on a machine that permits ICMP, or start TASK-008
(database). TASK-008 does not depend on the service work.
