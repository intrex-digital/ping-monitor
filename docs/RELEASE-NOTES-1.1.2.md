# PulseMonitor 1.1.2

The installer now completes on a real Windows machine, and the statistics screen returns data.

## Why setup kept failing

Three separate installer defects sat behind the "database could not be created" message:

1. **The role and database were created with empty names.** A variable `$application` was never
   defined, so `CREATE ROLE` created a role called `LOGIN`, the database was created with a shifted
   command, and the saved connection string had no username. PostgreSQL then answered
   `password authentication failed for user "hsjob"`. The script now uses the `pingmonitor`
   parameter everywhere and verifies both objects exist before continuing.
2. **The schema migration was aborted by PowerShell, not by PostgreSQL.** Alembic logs to stderr, and
   PowerShell 5.1 with `ErrorActionPreference = Stop` treats native stderr as a terminating error.
   The migration itself succeeded; the installer then stopped. It now runs the application with
   redirected streams and checks the process exit code.
3. **A recursive ACL change emptied the permissions of open log files**, which is why the error dialog
   said the log could not be read. The inheritance change is now applied to the folder only, then the
   grants recursively, and the service account is granted the configuration file explicitly.

## What is verified

On this machine, with the bundled PostgreSQL and both services:

- Both `PulseMonitor` and `PulseMonitorDatabase` run as `LocalService`, `Automatic`, and `/healthz`
  reports `{"status":"ready","database":true,"engine":true}`.
- The all-in-one smoke suite passes **16 of 16** checks: sign in, hosts, statistics, pause, log,
  settings, import preview, removal, sign-out, live snapshots, and a streamed ping.
- Live monitoring works: loopback 3/3 replies, `8.8.8.8` 2/2 replies at 29–32 ms, and the live
  channel shows both hosts `up`.
- The dashboard answers on `http://127.0.0.1:59698/` and on the machine's LAN address; `/healthz`
  answers only on loopback (`404` elsewhere); PostgreSQL listens only on `127.0.0.1:15432`.
- `PulseMonitor.exe --version` prints `1.1.2` as a standard user, without needing the protected
  configuration.

## Also fixed

- The 24-hour/7-day latency chart query never compiled (`func.make_interval(secs=...)` is not valid
  SQLAlchemy), so `/api/hosts/{id}/statistics` returned 500 for every range. It is now built as a
  testable statement and returns bucketed points.
- The setup supports unattended installs: `/ADDRESS=`, `/PORT=` and `/PASSFILE=`. A password file keeps
  the secret off the command line; the same checks the wizard performs still run.
- Every installer script's output is captured under `%ProgramData%\PulseMonitor\logs`, and the failure
  dialog shows the real PostgreSQL or application-service log.

## Install

1. Run **PulseMonitor-Setup.exe** as administrator.
2. Choose the address, the port (59698) and a password of at least 12 characters.
3. Open **PulseMonitor** from the desktop or Start menu: `http://localhost:59698/`.

Upgrade over 1.1.x if you already have it installed; the database is dumped before files are replaced.

## Requirements

- Windows 10 or 11, 64-bit, administrator rights to install.
- About 300 MB of disk space.

## Known limitations

- The installer is not code-signed; SmartScreen warns on first run.
- One administrator account, HTTP on the local network, IPv4 only.
- The full clean-VM, reboot and 24-hour soak checks remain release gates (`docs/RELEASING.md`).
