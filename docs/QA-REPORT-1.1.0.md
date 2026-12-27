# QA Report — 1.1.0

**Date:** 12 December 2026
**Scope:** the 1.1.0 production-readiness pass; every item in `docs/GAP-ANALYSIS.md`.
**Build:** `installer/output/PulseMonitor-Setup.exe`, 74.6 MB, compiled from this tree.

This records what was run, what it produced, and what is still unverified. A claim is only made here
for something that actually ran.

## 1. Automated suites

| Suite | Command | Result |
|---|---|---|
| Backend tests | `python -m pytest` | **282 passed**, 81 skipped (integration, no PostgreSQL on this machine), 3 deselected (live ICMP) |
| Backend lint | `python -m ruff check .` | **clean**, 112 files |
| Backend format | `python -m ruff format --check .` | **clean**, 112 files |
| Backend types | `python -m mypy .` | **clean**, 110 files, strict |
| Frontend tests | `npx vitest run` | **66 passed**, 17 files |
| Frontend types | `npx tsc --noEmit` | **clean** |
| Frontend lint | `npx eslint .` | **clean** |
| Frontend format | `npx prettier --check .` | **clean** |
| Frontend build | `npx vite build` | **succeeded**, 757 kB (223 kB gzip) |

The backend suite now runs on a machine with no database. Before 1.1.0 it did not: a unit test drove
the real host routes and failed with `ConnectionRefusedError`. The services those routes need are now
stubbed in that test, and `tests/conftest.py` adds the test client's host name to the HTTP guard's
allowlist.

On this machine the integration tests still skip because the development PostgreSQL is not reachable
from this session. CI runs them against a PostgreSQL 17 service.

## 2. New regression tests for the 1.1.0 fixes

| Fix | Test |
|---|---|
| The uninstaller's stray `=` statement | `build-installer.ps1` parses every script and rejects an operator at the start of a statement; the installer then compiles |
| Upgrade backup without a password | `tests/test_service_modes.py::test_the_backup_never_puts_the_password_on_the_command_line` — asserts the secret is absent from the argv and present in `PGPASSWORD` |
| A missing `pg_dump` | `test_a_missing_pg_dump_is_refused_without_running_anything` |
| A dump failure is one line, not a traceback | `test_a_failed_dump_reports_one_line` |
| A busy port is reported with its address | `test_a_busy_port_is_reported_with_the_address` |
| Hostname in the network tools | `test_a_hostname_is_resolved_before_the_ping_runs`, `test_a_hostname_that_does_not_resolve_is_refused` |
| Tool concurrency cap | `test_too_many_runs_at_once_are_refused` |
| Host and Origin guard, headers, docs off, JSON 404, probe | `tests/test_http_guard.py` (14 tests) |
| Interval floor | `tests/test_settings_validation.py` (5 tests) |
| Import row cap | `test_a_file_over_the_row_limit_is_refused` |
| Chart covers the window | `tests/test_chart_buckets.py` (4 tests) |
| Loss warning window | `tests/test_state.py` (5 new tests) |
| Deleted-host results are dropped | `test_results_for_a_deleted_host_are_dropped_from_the_buffer` |
| Session expiry redirect | `src/app/SessionExpiryGuard.test.tsx`, `src/services/api.test.ts` |
| Log date filter | `src/features/logs/LogsPage.test.tsx` |
| Loss-based warning on the dashboard | `src/features/dashboard/DashboardPage.test.tsx` |
| Audit records without secrets | `tests/test_audit.py` (4 tests) |

## 3. Installer

`installer/scripts/build-installer.ps1 -SkipApp` ran to completion:

```
All installer scripts parse.
Successful compile (107.703 sec).
Release build: installer/output/PulseMonitor-Setup.exe (74.6 MB)
```

The compile proves the Inno Pascal script and every embedded `.ps1` are syntactically valid, and that
the staged files exist. It does **not** prove an install.

## 3a. The packaged executable

Started `installer/output/PulseMonitor/PulseMonitor.exe` on `127.0.0.1:59999` with an unreachable
database, so the degraded path was exercised at the same time:

| Request | Result |
|---|---|
| `PulseMonitor.exe --version` | `1.1.0` |
| `GET /` | `200`, `text/html` |
| `GET /api/auth/session` | `401` |
| `GET /api/docs` | `404` |
| `GET /healthz` (loopback) | `503`, database not ready |
| `GET /api/auth/session` with `Host: evil.example` | `400` |
| Response headers | CSP present, `X-Content-Type-Options: nosniff` |

The log showed the application starting while the engine retried
(`the monitor engine could not start yet ... retrying every 5 s while the dashboard stays available`)
and the probe reporting the database down. That is the `AR2` fix working in the built product, not
only in a unit test.

## 4. Not verified here

| Item | Why | How to verify |
|---|---|---|
| Install on a clean VM, reboot, upgrade, uninstall | needs administrator rights and a clean machine; this session has neither | `docs/RELEASING.md` checklist |
| The loopback second socket on a real address | needs a bound LAN address and the service | install with a specific address, open `localhost` and the address |
| The installer's fatal-failure path | needs a forced failure on a clean VM | break the database step, confirm setup stops and removes the service |
| The 24-hour 500-host run | time | `TASK-039` |
| Browser-driven end-to-end tests | not written | Playwright against the packaged build |
| An independent accessibility audit | not commissioned | TASK-040 |
| Integration tests against PostgreSQL on this machine | the development instance is not reachable | CI, or start the portable instance per `README.md` |
| Live ICMP from this session | the sandbox denies ICMP | `python -m pytest -m live` on a normal machine; Phase 2 measured it |

## 5. Security checks done by hand

- `GET /api/openapi.json` and `/api/docs` answer `404` with no `PINGMONITOR_ENABLE_DOCS`.
- A request with `Host: evil.example` answers `400`; a cross-origin `POST` answers `403`.
- Responses carry CSP, `nosniff`, `DENY`, `no-referrer` and `Permissions-Policy`.
- `/healthz` answers `200/503` from `127.0.0.1` and `404` from another address.
- The audit logger records login success/failure, logout, password change, host changes and tool runs
  with the client address, and never a password or token.
- No plaintext application password is written by a new install; a 1.0.x
  `application-password.txt` is deleted by `init-database.ps1`.
- The configuration folder is restricted to Administrators, SYSTEM and LocalService.

## 6. What changed since the 1.0.2 report

The 1.0.2 report is `docs/QA-REPORT.md`. Three of its "not verified" items were defects rather than
unknowns, and they are fixed: the uninstaller never ran, the upgrade backup could not authenticate,
and installer failures still ended in a success dialog. The full list, with evidence, is in
`docs/GAP-ANALYSIS.md`.
