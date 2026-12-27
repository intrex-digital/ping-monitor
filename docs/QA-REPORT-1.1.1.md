# QA Report — 1.1.1

> **Superseded.** 1.1.1 could not install (role name, migration stderr, ACL) and its statistics
> endpoint returned 500. See `docs/QA-REPORT-1.1.2.md`, which was verified by installing on the device.

**Date:** 12 December 2026
**Scope:** the database step of the installer. Everything else is unchanged from 1.1.0.
**Build:** `installer/output/PulseMonitor-Setup.exe`, 74.6 MB (78,205,898 bytes), SHA-256
`969f43100948c6b4f4f474d503ddcd84dce6f01864b9b1dd76c322c1136a9f35`.
**Published:** `v1.1.1`, asset uploaded; GitHub reports the same SHA-256 digest.

## The defect

Setup stopped at "The database could not be created" on a real machine. The installer was elevated, so
`initdb` ran as an administrator, while `postgres.exe` runs as `NT AUTHORITY\LocalService`. PostgreSQL
documents that the cluster must be created by the account that will run the server. The old dialog also
read `postgres.log`, which WinSW does not write, so it explained nothing.

## What changed

- `initdb` runs through a one-shot Scheduled Task as `LocalService`, with the superuser password in a
  file readable only by that account, and its output captured in `logs\initdb.log`.
- If a task cannot be created, `initdb` runs as the administrator and the data directory is given to
  `LocalService` (`icacls /setowner`).
- An existing cluster from 1.0.x is repaired the same way before the service starts, so re-running
  setup can work.
- A failed start reports the tails of `PulseMonitorDatabase.out.log`, `.err.log`, `.wrapper.log`,
  `postgres.log` and `initdb.log`.
- The service account is verified by SID, not by the English name in `sc qc`.

## What was verified here

| Check | Result |
|---|---|
| `init-database.ps1` and `install-service.ps1` parse (PowerShell AST) | pass |
| Installer compiles (`build-installer.ps1`) | pass |
| Cluster created with the same arguments as the installer, as a non-administrator account | pass (`initdb` exit 0) |
| `postgresql.conf` gains `port` and `listen_addresses` and PostgreSQL starts on that port | pass |
| `psql` connects as `postgres` with the generated password and runs a query | pass (`1`) |
| Backend and frontend suites | unchanged from 1.1.0, all pass |
| Packaged executable still reports 1.1.1 and serves the dashboard | see the 1.1.0 report; version string re-checked |

The rehearsal used a workspace data directory because this session has no administrator rights. It
proves the command construction, `initdb` arguments, configuration and start path, but **not** the
Scheduled Task, the WinSW service, or the ACL calls, which need elevation.

## Not verified

| Item | Why | How to verify |
|---|---|---|
| The full install on a clean VM | needs administrator rights | `docs/RELEASING.md` |
| `initdb` under a real Scheduled Task as `LocalService` | needs administrator rights | the clean-VM run; `logs\initdb.log` will show it |
| Repair of a 1.0.x data directory | needs such an installation | run 1.1.1 over 1.0.2, then upgrade |
| The failure dialog's new log tail | needs a failure | break the database step deliberately on a VM |

If setup stops again, the dialog now includes the last lines of the PostgreSQL service log. That text,
or `%ProgramData%\PulseMonitor\logs`, is what a diagnosis needs.
