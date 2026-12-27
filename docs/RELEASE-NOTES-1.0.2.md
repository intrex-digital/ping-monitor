# PulseMonitor 1.0.2

Improves the database step after setup still failed on 1.0.1.

## What changed

- **The failure dialog now shows the reason on screen.** It prints the last ten lines of
  `%ProgramData%\PulseMonitor\logs\init-database.log` instead of only naming the file, so a failure can
  be reported with one screenshot. The service step does the same with `service.log`.
- **Setting the service account is tolerant.** `sc.exe` is called without a password first, which is
  the form Windows documents for a built-in account such as `LocalService`, and only falls back to an
  explicit empty password. The result is then read back with `sc qc` and the step fails if the account
  did not change — previously a refused form aborted the whole database step.
- The same fallback applies when the application service is registered.

## If setup still stops

The dialog will now show the last lines of the log. Please send them, or attach:

```
C:\ProgramData\PulseMonitor\logs\init-database.log
C:\ProgramData\PulseMonitor\logs\postgres.log
```

Setup can be run again over a failed attempt: it keeps the data directory, resets the role password
and picks up at the step that failed.

## Install

1. Download `PulseMonitor-Setup.exe`, right-click, **Run as administrator**
   (SmartScreen: **More info** → **Run anyway**).
2. Choose the address, the port (59698) and an administrator password of at least 12 characters.
3. Open **PulseMonitor** from the desktop or Start menu: `http://localhost:59698/`.

After a successful install, `services.msc` should list **PulseMonitor** and **PulseMonitorDatabase**,
both Running.
