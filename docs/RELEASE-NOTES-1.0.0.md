# PingMonitor 1.0.0

A Windows dashboard that watches whether hosts answer, records how long every ping took, and shows
the history when something goes down.

## Install

1. Download `PingMonitor-Setup.exe`.
2. Right-click and choose **Run as administrator**. Windows SmartScreen will warn you because the
   file is not code-signed yet: choose **More info**, then **Run anyway**.
3. Choose the address to listen on, the port and an administrator password.
   - `0.0.0.0` lets other machines on your network open the dashboard; `127.0.0.1` keeps it on this
     computer only.
   - The default port is 59698.
   - The password must be at least 12 characters. Write it down: there is no way back in without it.
4. When setup finishes, open **PingMonitor** from the desktop or the Start menu.

The dashboard is then at `http://localhost:59698/` and the monitor runs as a Windows service, so it
keeps watching with nobody signed in and starts again after a reboot.

## What it does

- **Hosts**: add them one at a time or import a CSV/TSV list. Each host has a name, a group and room
  for notes.
- **Live dashboard**: every host's state and latency, updated once a second, with warning, down and
  paused states. A count of hosts in each state filters the table.
- **History**: latency charts per host over 1 hour, 24 hours or 7 days, with failures marked. TX, RX,
  success, loss and the latency range for the same window.
- **Log**: every outage with when it started, when it ended and how long it lasted.
- **Tools**: an on-demand ping or traceroute to any address, streamed as it runs.
- **Settings**: the interval, timeout, failure threshold and warning levels, applied without a
  restart, plus changing the administrator password.
- **Your data stays here**: PostgreSQL runs privately on this machine and is only reachable from
  `127.0.0.1`. Nothing is sent anywhere.

## Requirements

- Windows 10 or 11, 64-bit.
- Administrator rights to install (it registers a service and opens a firewall port).
- About 300 MB of disk space.
- The dashboard port must be free; setup checks before it continues.

## Known limitations

- **The installer is not code-signed.** SmartScreen warns on first run; the steps above get past it.
- The Microsoft Visual C++ runtime is normally already present on Windows 10 and 11. If PostgreSQL
  will not start, install `vc_redist.x64.exe` from Microsoft.
- Only one administrator account exists, by design.
- The dashboard speaks plain HTTP on the local network. Do not expose port 59698 to the internet.

## Uninstalling

Run **Uninstall PingMonitor** from the Start menu. You will be asked whether to keep the monitoring
history and settings; choose **Yes** to keep them so a later install finds them again.

## data and logs

- History and settings: `%ProgramData%\PingMonitor`
- Logs: `%ProgramData%\PingMonitor\logs`
