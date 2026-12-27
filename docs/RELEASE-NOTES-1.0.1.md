# PulseMonitor 1.0.1

Fixes the database step, which failed on 1.0.0 with *"Creating the database failed."*

## What was wrong

The setup started PostgreSQL with `pg_ctl`, which launches `postgres.exe` as the user running setup —
an administrator. PostgreSQL refuses that outright:

```
Execution of PostgreSQL by a user with administrative permissions is not permitted.
```

A second problem sat behind it: PostgreSQL 16 removed the built-in Windows service entry point
(`runservice`), so registering the database with `pg_ctl register` or `sc create` is not possible
either.

## What changed

- **The database now runs as its own Windows service**, `PulseMonitorDatabase`, hosted by the WinSW
  wrapper that already ships with the product and running as `LocalService`. That is a non-admin
  account, so PostgreSQL starts, and it also means the database **comes back after a reboot** —
  something 1.0.0 did not do at all.
- The application service now declares a dependency on it, so Windows starts the database first.
- Port and listen address are written to `postgresql.conf` instead of being passed on a command
  line, which removes a class of quoting failure.
- The setup message on failure now points at
  `%ProgramData%\PulseMonitor\logs\init-database.log`, which records every step, instead of asking
  you to run a script by hand.
- Re-running the setup repairs an interrupted install: it creates a missing data directory, sets the
  role's password again, and skips a database that already exists.
- Fixed the paths the installer uses for the program and its scripts, which would have broken the
  service step and left the uninstaller unable to remove the services.
- The uninstaller now removes both services.

## If you installed 1.0.0

Run this setup again. If it stops, the log file above names the step; please attach it to an issue.

## Install

1. Download `PulseMonitor-Setup.exe`.
2. Right-click, **Run as administrator**. SmartScreen warns because the file is not code-signed:
   **More info** → **Run anyway**.
3. Choose the address to listen on (`0.0.0.0` for your network, `127.0.0.1` for this computer only),
   the port (59698), and an administrator password of at least 12 characters.
4. Open **PulseMonitor** from the desktop or Start menu: `http://localhost:59698/`.

After installing, `PulseMonitor` and `PulseMonitorDatabase` should both show as Running in
`services.msc`, and monitoring continues after a reboot.
