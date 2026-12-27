# PulseMonitor 1.1.1

Fixes the database step that could still stop setup on a real machine.

## What was wrong

The installer ran `initdb` **as the administrator**, then ran PostgreSQL as `NT AUTHORITY\LocalService`.
PostgreSQL's own documentation says the cluster must be created by the account that will run the
server: "initdb must be run as the user that will own the server process, because the server needs to
have access to the files and directories that initdb creates." A cluster created by an elevated
installer could therefore be unusable by the service account, and setup stopped at "The database could
not be created".

The old failure dialog also read the wrong log file (`postgres.log`), which is usually absent, so it
showed nothing useful.

## What changed

- **The cluster is created as `LocalService`.** On a fresh install, `initdb` runs through a one-shot
  Scheduled Task under `NT AUTHORITY\LocalService`, with the superuser password passed in a file only
  that account can read. If a task cannot be created (an edition or policy that forbids it), setup
  falls back to `initdb` as the administrator and then gives the data directory to `LocalService`.
- **An existing cluster is repaired.** A data directory left by 1.0.x is given to `LocalService`
  (`icacls /setowner`) and its access list re-applied, so re-running setup over a failed attempt can
  work instead of failing again.
- **The failure dialog shows the real log.** It now includes the WinSW service log
  (`PulseMonitorDatabase.out.log` / `.err.log` / `.wrapper.log`), PostgreSQL's log and the `initdb`
  output, not a file that is normally absent.
- **The service account is verified by SID**, not by matching the English name in `sc qc`, so a
  localised Windows is handled correctly.
- The `initdb` output is written to `logs\initdb.log`, and the one-shot task's temporary directory is
  inside `%ProgramData%\PulseMonitor`, which `LocalService` can write.

## Install

1. Download `PulseMonitor-Setup.exe` and run it as administrator.
2. Choose the address, the port (59698) and an administrator password of at least 12 characters.
3. Open **PulseMonitor** from the desktop or Start menu: `http://localhost:59698/`.

If setup stops at the database step again, the dialog now shows the last lines of the PostgreSQL
service log. Please attach that text or the files in `%ProgramData%\PulseMonitor\logs`.

## Also in this release

All of 1.1.0's fixes are included: a working uninstaller, an upgrade that can back up and replace a
running install, hostnames in the network tools, whole-window charts, the security controls, the
dashboard design work and CI. See `RELEASE-NOTES-1.1.0.md`.

## Requirements

- Windows 10 or 11, 64-bit.
- Administrator rights to install.
- About 300 MB of disk space.

## Known limitations

- **The installer is not code-signed.** SmartScreen warns on first run.
- One administrator account, HTTP on the local network, IPv4 only.
- The clean-VM checklist in `docs/RELEASING.md` is still the release gate.
