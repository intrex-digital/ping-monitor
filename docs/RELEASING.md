# Releasing PulseMonitor

The release artifact is **`installer/output/PulseMonitor-Setup.exe`**. It contains the web UI, the
Python application, the monitor engine, PostgreSQL 17, the WinSW service wrapper and the Visual C++
redistributable, so a user needs nothing else installed.

## Build it

```powershell
powershell -ExecutionPolicy Bypass -File installer/scripts/build-installer.ps1
```

PowerShell 7 (`pwsh`) works too. The chain:

1. checks that every installer script parses, and rejects a statement that starts with an operator
   (PowerShell parses a line beginning ` = 'name'` as a command, which is how a broken uninstaller
   shipped once);
2. builds the web UI and packages the application with PyInstaller;
3. stages PostgreSQL's `bin`, `lib` and `share` folders;
4. compiles `installer/PulseMonitor.iss` and checks the output exists.

Requirements on the build machine:

- Python 3.12 with the backend development dependencies installed (`requirements-dev.txt`,
  including the pinned PyInstaller release), Node.js and npm.
- **Inno Setup 6.** It can be installed normally, or extracted without administrator rights:

  ```powershell
  Invoke-WebRequest 'https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-6.7.4.exe' -OutFile "$env:TEMP\inno.exe"
  & "$env:TEMP\inno.exe" /PORTABLE=1 /SILENT /SUPPRESSMSGBOXES /CURRENTUSER /DIR="$env:LOCALAPPDATA\Programs\InnoSetup"
  ```

- A PostgreSQL installation to take the binaries from. The private development copy is used by
  default; pass `-PostgresDir "C:\Program Files\PostgreSQL\17"` to use another.

`installer/pgsql/`, `installer/redist/` and `installer/output/` are build products and are ignored by
git. `build-installer.ps1` fetches `vc_redist.x64.exe` when it is missing.

## Test it before tagging

1. `python -m pytest`, `ruff check .`, `ruff format --check .`, `mypy .` in `backend/`.
2. `npx prettier --check .`, `npx eslint .`, `npx tsc --noEmit`, `npx vitest run`, `npx vite build`
   in `frontend/`.
3. Start the packaged folder and run the smoke script against it:

   ```powershell
   cd backend
   python scripts/qa_smoke.py --base-url https://127.0.0.1:59698 --password "<admin password>"
   ```

4. The clean-VM checklist below. CI (`.github/workflows/ci.yml`) covers steps 1–2 and an end-to-end
   run against PostgreSQL on every push; the installer itself is only compiled there.

## Publish it on GitHub

```powershell
$version = "2.0.24" # Set this to the version being released.
git tag -a "v$version" -m "PulseMonitor $version"
git push origin main --tags
gh release create "v$version" installer/output/PulseMonitor-Setup.exe `
  --title "PulseMonitor $version" `
  --notes-file "docs/RELEASE-NOTES-$version.md"
```

Without the GitHub CLI, create the release in the browser and attach the file.

## What the installer does

1. Asks for the address to listen on (a local IPv4 address, `127.0.0.1`, or `0.0.0.0`) and web port
   (59698 by default). A new installation also asks for the first administrator username and
   password; an upgrade preserves the existing username and asks only for a password. The address
   and port are checked before the page is accepted.
2. On an upgrade, stops both services and dumps the database through
   `PulseMonitor.exe --backup-database`, which reads the password from the encrypted configuration. If
   either fails, nothing is changed.
3. Copies the application to `%ProgramFiles%\PulseMonitor` and PostgreSQL beside it.
4. Runs `initdb` with a generated superuser password on 15432 or the next free port, creates the
   `pingmonitor` role and database, and stores the connection string protected with Windows DPAPI.
5. Applies the database schema, creates the first administrator account or updates the existing
   administrator password, registers both services as
   `LocalService` with an automatic start, opens the firewall port (skipped for a loopback-only
   dashboard), waits for `/healthz` to report `ready`, and adds the shortcuts.
   On an upgrade, hosts, history, users and settings are kept, and the services are re-registered so
   they pick up the new program and configuration.
6. On a failure at any of those steps, shows the tail of the log, removes the services it registered,
   and rolls the files back. A failed install no longer looks like a successful one.
7. On uninstall, removes both services and the firewall rule, and asks whether to keep the data; only
   an explicit **No** deletes it.

## Before the first public release, check these on a clean Windows VM

These are the checks the build machine cannot do:

- [ ] The installer runs to completion and opens the dashboard at `https://localhost:59698/`.
- [ ] The database step completes: `%ProgramData%\PulseMonitor\logs\initdb.log` ends with success and
      `Get-Content %ProgramData%\PulseMonitor\logs\PulseMonitorDatabase.*.log` shows "database system is
      ready to accept connections".
- [ ] `sc qc PulseMonitor` and `sc qc PulseMonitorDatabase` show `LocalService` and `AUTO_START`.
- [ ] For the default self-signed certificate, the local-only check
      `curl.exe --insecure --fail https://127.0.0.1:59698/healthz` reports `status: ready`.
- [ ] Sign in with the username and password chosen during setup; confirm that an account with
      two-factor authentication enabled is prompted for its code on a separate screen.
- [ ] Add a host from another machine through the firewall (address `0.0.0.0`).
- [ ] Install again with a specific LAN address; both that address and `localhost` answer.
- [ ] Reboot; both services are `Running`, `/healthz` is ready and the log continues.
- [ ] Upgrade from 1.0.2; hosts, history and settings remain and a dump lands in
      `%ProgramData%\PulseMonitor\backup`.
- [ ] Upgrade from PingMonitor 1.9.x; both legacy services stop, the PostgreSQL cluster and
      configuration move from `%ProgramData%\PingMonitor`, and old service registrations are removed.
      The pre-upgrade dump is retained in `%ProgramData%\PingMonitor\backup`.
- [ ] On an upgrade, the wizard accepts a web port owned by the old PulseMonitor/PingMonitor process
      but rejects a listener owned by another executable.
- [ ] Upgrade a PostgreSQL database from revision `0007` through `head`; migrations complete and the
      `notification_outbox` status constraint is named `ck_notification_outbox_status`.
- [ ] Uninstall keeping the data, reinstall, and find the data.
- [ ] Uninstall deleting the data; no service, file or firewall rule remains.
- [ ] Try an address the machine does not own; the wizard refuses it.
- [ ] Try a port already in use; the wizard refuses it.

## Version 2 data migration and legacy retirement

Targets are canonical for monitoring configuration. `targets.legacy_host_id` explicitly links a target
to the stable ID used by `/api/hosts`; never assume host and target IDs are equal. The physical `hosts`
table remains after cutover because API compatibility and history depend on those IDs.

1. Back up `%ProgramData%\PulseMonitor` and apply migrations with `PulseMonitor.exe --migrate`.
2. Schedule a maintenance window and stop `PulseMonitor` so neither legacy nor v2 telemetry changes
   during verification.
3. Run `PulseMonitor.exe --backfill-v2`. It locks `hosts`, `ping_results` (and its partitions),
   `ping_hourly` and `status_events` for one transaction. Require `"ok": true`, all mapping/config
   parity checks and telemetry counts/checksums to pass; save the JSON report.
4. Run `PulseMonitor.exe --backfill-v2 --verify-only` before restarting the service.
5. Start the service in compatibility/shadow mode and run
   `PulseMonitor.exe --shadow-compare --days 7` repeatedly. Investigate every mismatch and compare
   legacy outages with `target_health_events`.
6. Run `PulseMonitor.exe --maintenance-v2 --dry-run`, then without `--dry-run`; schedule it daily.
   It creates future partitions and drops only data past retention. A raw partition without 1-minute
   rollups is skipped and reported, never dropped.
7. Schedule the synthetic soak against a copy:
   `python scripts/load_test_v2.py --targets 500 --duration-hours 24 --speed 1`. Record
   ingest/evaluate p95 and database size; the 24-hour run is a release gate.
8. After backfill, shadow and soak gates pass, set `PINGMONITOR_V2_RUNTIME=1` to stop the legacy
   runner, then run `PulseMonitor.exe --retire-legacy --confirm`. Retirement archives legacy telemetry
   and event tables but preserves `hosts`. Keep the archive until the next successful release.

The backfill is idempotent, so a failed verification rolls back and can be retried. `--no-freeze` is
for a stopped-service copy only; it voids the consistency guarantee. Do not run `--retire-legacy`
before the explicit ID mapping, backfill and shadow parity have been verified.

## Known limitations

- **The executable is unsigned.** Windows SmartScreen will warn on first run. A code-signing
  certificate removes that; until then the release notes mention it.
- The installer is exercised only on Windows 10 and 11 x64; the script sets `MinVersion=10.0`.
- The web listener uses HTTPS. Its default certificate is self-signed, so clients must trust the
  approved certificate or install a deployment certificate; do not bypass unexpected certificate
  or hostname errors.

## Dependencies bundled for the user

- **PostgreSQL 17.9** — `bin`, `lib` and `share` from the build machine's installation. `pgAdmin 4` is
  not bundled (it is 690 MB on its own).
- **Microsoft Visual C++ 2015-2022 Redistributable (x64)** — PostgreSQL is built against it and a
  machine that has never run a Visual C++ application cannot start it. Installed only when
  `vcruntime140.dll`, `vcruntime140_1.dll` or `msvcp140.dll` is missing from `System32`.
- **WinSW 2.14.2** — the service wrapper for both services.
