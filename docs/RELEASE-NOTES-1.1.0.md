# PulseMonitor 1.1.0

This release makes the product installable, upgradable and uninstallable for real, and closes the
security and reliability gaps found after 1.0.2.

## Install

1. Download `PulseMonitor-Setup.exe`.
2. Right-click and choose **Run as administrator**. SmartScreen warns because the file is not
   code-signed: **More info** → **Run anyway**.
3. Choose the address to listen on, the port and an administrator password.
   - `0.0.0.0` lets other machines on your network open the dashboard; `127.0.0.1` keeps it on this
     computer only. A specific local address works from the network and as `localhost` on this machine.
   - The default port is 59698. Setup refuses a port that is in use, and an address this machine does
     not own.
   - The password must be at least 12 characters. Write it down: there is no way back in without it.
4. Open **PulseMonitor** from the desktop or the Start menu: `http://localhost:59698/`.

Setup now stops with an explanation if a step fails, and undoes what it started. A failed install no
longer reports success.

## Fixed in this release

- **Uninstall did not work.** The uninstaller script contained a syntax error, so 1.0.1 and 1.0.2 left
  both services registered. It now removes `PulseMonitor` and `PulseMonitorDatabase`, the firewall rule,
  and keeps your data unless you explicitly choose **No**.
- **Upgrades could not back up the database.** The pre-upgrade dump had no password. It now takes the
  password from the encrypted configuration, so an upgrade can proceed and leaves a dump in
  `%ProgramData%\PulseMonitor\backup`.
- **Upgrades could not replace running files.** Both services are stopped before the files are copied
  and started again afterwards.
- **A specific listen address broke `localhost`** and the shortcuts. The process now listens on the
  chosen address and on `127.0.0.1`.
- **The network tools did not accept hostnames.** A name is now resolved before the run starts.
- **24-hour and 7-day latency charts only showed the last few minutes.** The chart is aggregated over
  the whole selected range.
- **The database port was fixed at 15432.** Setup now uses 15432 or the next free port.
- **A deleted host could stall all ping history**, and the dashboard did not start if the database was
  not ready. Both are fixed: results for a deleted host are dropped, and the engine retries in the
  background while the dashboard serves.
- **The service log grew without limit.** It rotates at 10 MB with five files kept.

## Security

- Every request is checked for an expected `Host` (DNS-rebinding protection) and state-changing
  requests for a matching `Origin`; responses carry a strict Content Security Policy and the usual
  anti-framing and no-sniff headers.
- The API documentation is no longer exposed by an installed copy.
- The import accepts at most 2 MB and 2,000 rows; the ping interval cannot go below one second; at most
  four network tools run at once.
- Login, logout, password changes, host changes, imports and tool runs are recorded in the log with the
  source address.
- No plaintext password file is left in `%ProgramData%`, and the configuration folder is restricted to
  administrators and the service account.

## Also new

- A connection indicator in the top bar, a Warning state for packet loss as well as latency, live state
  on the host detail page, a date-range filter in the log, screen-reader announcements for Up/Down, and
  a card layout below 768 px.
- The session-expiry redirect: a dashboard left open for more than twelve hours asks for the password
  instead of failing quietly.
- Continuous integration on every push: backend and frontend checks against PostgreSQL, and an
  end-to-end HTTP/WebSocket smoke run.
- A user guide: `docs/USER-GUIDE.md`.

## Requirements

- Windows 10 or 11, 64-bit.
- Administrator rights to install (it registers services and opens a firewall port).
- About 300 MB of disk space.
- The dashboard port must be free; setup checks before it continues.

## Known limitations

- **The installer is not code-signed.** SmartScreen warns on first run; the steps above get past it.
- Only one administrator account exists, by design.
- The dashboard speaks plain HTTP on the local network. Do not expose the port to the internet.
- The installer has not yet been exercised on a clean VM by the build machine. The checklist is in
  `docs/RELEASING.md`.

## Uninstalling

Run **Uninstall PulseMonitor** from the Start menu. You will be asked whether to keep the monitoring
history and settings; choose **Yes** to keep them so a later install finds them again. Choosing **No**
deletes `%ProgramData%\PulseMonitor`.

## Data and logs

- History and settings: `%ProgramData%\PulseMonitor`
- Logs: `%ProgramData%\PulseMonitor\logs`
