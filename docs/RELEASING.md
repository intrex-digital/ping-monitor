# Releasing PingMonitor

The release artifact is **`installer/output/PingMonitor-Setup.exe`** (about 53 MB). It contains the
web UI, the Python application, the monitor engine, PostgreSQL 17 and the service wrapper, so a user
needs nothing else installed.

## Build it

```powershell
pwsh -File installer/scripts/build-installer.ps1
```

That runs three steps: builds the web UI and packages the application with PyInstaller, stages the
PostgreSQL `bin`, `lib` and `share` folders, then compiles `installer/pingmonitor.iss`.

Requirements on the build machine:

- Python 3.12 with the backend virtual environment (see `README.md`), Node.js and pnpm/npm.
- **Inno Setup 6.** It can be installed normally, or extracted without administrator rights:

  ```powershell
  Invoke-WebRequest 'https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-6.7.4.exe' -OutFile "$env:TEMP\inno.exe"
  & "$env:TEMP\inno.exe" /PORTABLE=1 /SILENT /SUPPRESSMSGBOXES /CURRENTUSER /DIR="$env:LOCALAPPDATA\Programs\InnoSetup"
  ```

- A PostgreSQL installation to take the binaries from. The private development copy is used by
  default; pass `-PostgresDir "C:\Program Files\PostgreSQL\17"` to use another.

`installer/pgsql/` and `installer/output/` are build products and are ignored by git.

## Publish it on GitHub

```powershell
git tag -a v1.0.0 -m "PingMonitor 1.0.0"
git push origin main --tags
gh release create v1.0.0 installer/output/PingMonitor-Setup.exe `
  --title "PingMonitor 1.0.0" `
  --notes-file docs/RELEASE-NOTES-1.0.0.md
```

Without the GitHub CLI, create the release in the browser and attach the file.

Suggested release notes are in `docs/RELEASE-NOTES-1.0.0.md`.

## What the installer does

1. Asks for the address to listen on (`0.0.0.0` by default, so the LAN can reach it), the web port
   (59698 by default) and the administrator password. The port is checked before the page is
   accepted.
2. Copies the application to `%ProgramFiles%\PingMonitor` and PostgreSQL beside it.
3. Runs `initdb` with a generated superuser password, creates the `pingmonitor` role and database,
   and stores the connection string protected with Windows DPAPI.
4. Applies the database schema and sets the administrator password.
5. Registers the service as `LocalService` with an automatic start, opens the firewall port and adds
   the shortcuts.
6. On an upgrade, dumps the database first. On uninstall, asks whether to keep the data.

## Before the first public release, check these on a clean Windows VM

These have **not** been proved yet — the build machine has no administrator rights and no clean VM:

- [ ] The installer runs to completion and opens the dashboard at `http://localhost:59698/`.
- [ ] `sc qc PingMonitor` shows `LocalService` and `AUTO_START`.
- [ ] Sign in with the password chosen during setup.
- [ ] Add a host on another machine through the firewall.
- [ ] Reboot; the service is `Running` and the log in `%ProgramData%\PingMonitor\logs` continues.
- [ ] Upgrade to a second build; the backup lands in `%ProgramData%\PingMonitor\backup`.
- [ ] Uninstall both ways: keeping the data, and deleting it.

## Known limitations

- **The executable is unsigned.** Windows SmartScreen will warn on first run. A code-signing
  certificate removes that; until then the release notes should mention it.
- The installer is exercised only on Windows 10 and 11 x64; the script sets `MinVersion=10.0`.

## Dependencies bundled for the user

- **PostgreSQL 17.9** — `bin`, `lib` and `share` from the build machine's installation.
- **Microsoft Visual C++ 2015-2022 Redistributable (x64)** — PostgreSQL is built against it and a
  machine that has never run a Visual C++ application cannot start it. `build-installer.ps1` fetches
  `vc_redist.x64.exe` into `installer/redist/` (24 MB, ignored by git) and the setup installs it
  before copying any file, but only when `vcruntime140.dll`, `vcruntime140_1.dll` or `msvcp140.dll`
  is missing from `System32`. A clean Windows installation is the case this exists for.
- **WinSW 2.14.2** — the service wrapper.
