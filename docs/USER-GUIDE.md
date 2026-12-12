# PingMonitor User Guide

This is how to install and use PingMonitor 1.1.0. For what it does and why, see `PRD.md`; for how it
works inside, see `ARCHITECTURE.md`.

## Install

1. Run **PingMonitor-Setup.exe** as administrator.
   Windows SmartScreen warns because the file is not code-signed yet: choose **More info**, then
   **Run anyway**.
2. Choose the address the dashboard should listen on:
   - `0.0.0.0` — every network interface, so other machines can open the dashboard.
   - `127.0.0.1` — this computer only.
   - one of this machine's own IPv4 addresses — that address from the network, and `localhost` on this
     machine.

   A typo or an address that belongs to another machine is refused before anything is installed.
3. Choose the port. The default is **59698**; setup refuses a port that is already in use.
4. Choose an administrator password of at least 12 characters and write it down. There is no way back
   into the dashboard without it; the reset script runs on the host machine only.
5. Finish, then open **PingMonitor** from the desktop or the Start menu, or browse to
   `http://localhost:59698/`.

Setup creates the database, its credentials and both Windows services, and checks that the dashboard
reports ready before it finishes. If a step fails, it says which one and shows the last lines of the
log; nothing is left half-installed.

## Sign in

Enter the administrator password. The session lasts 12 hours; when it expires the page returns to the
login form on its own. After several wrong passwords the form slows down, then refuses for five
minutes.

## Dashboard

The console is one page with no sidebar. The search field and the four buttons — **Add Host**,
**Import**, **Export**, **Reset All Ping Stats** — sit above the live grid. **Logs**, **Public view**,
**Settings** and **Tools** are in the top bar; Logs, Settings and Tools are pages, while Add/Edit and
Import are pop-ups.

The landing page at `/` is the public status page. **Go to Console** asks for the password and opens
the console at `/console`.

The grid shows every host, updated once a second:

| Column | Meaning |
|---|---|
| Description / Host | The name you gave it and its IPv4 address or hostname |
| Status | **UP**, **DOWN**, **PAUSED** or **WAITING**, with a coloured dot |
| Latency | The last reply; `—` when there is none |
| Sent / Received / Loss % | Totals since the service started or the last reset |
| Last 10M Sent / Received / Loss % | The same counters for the last ten minutes |
| Status Duration | How long the displayed state has lasted |
| Time | When the row was last refreshed |
| Action | Edit, Delete and Reset |

A host that is up but slow or losing packets keeps the **UP** word and turns amber.

The dot and the word at the top right say whether the live channel is connected. If it says
**Offline**, the values are old; the connection retries by itself and a banner shows the last data.

Below 768 pixels wide the grid becomes a list of cards.

## Host management

Host add, edit and delete are console-only.

- **Add Host** asks for a description (required) and a host (an IPv4 address or hostname); group and
  notes are optional.
- **Edit** changes the details.
- **Delete** removes the host with its results and outage history after a confirmation that names it.
- **Reset** clears that host's counters and stored results; the host and its outage log stay.
- **Reset All Ping Stats** does the same for every host after a confirmation.

An invalid address and a duplicate address are both refused, the duplicate with the name of the host
that already uses it.

## Import from a file

**Import** opens a pop-up and accepts a `.csv` or `.tsv` file up to 2 MB and 2,000 rows, with the
columns `name,address` and optionally `group,notes`. A header row is optional and the column names may
be `name`/`host`/`hostname` and `address`/`ip`/`ip address`.

Choosing a file previews it: every row is marked **Will be added**, **Duplicate** or **Invalid**, with
the reason. Nothing is written until you press **Add N hosts**. A sample file is available from the
same pop-up. Files saved by Excel as Windows-1252 and tab-separated are read correctly.

## Host detail

Select a host's description on the dashboard. A pop-up shows its state, statistics for a time range
(1 hour, 24 hours or 7 days), a latency chart and its outage history.

- TX is the number of pings sent and RX the number answered.
- Success and loss are percentages of TX.
- Min, average and max are for answered pings only.
- **No reply is shown as `—`, never as `0 ms`.**
- The chart covers the whole selected range and marks a bucket with no reply at the bottom.

## Logs

**Logs** is the one separate page. It lists outages: which host, when it went down, when it recovered
and how long it lasted. An outage still running says **Still down** and its duration counts to now.
Filter by host, by outcome (All, Still down, Recovered) and by date range (All time, last hour, last 24
hours, last 7 days). The PingMonitor name in the top bar returns to the console.

## Public view

`http://<machine>:59698/` is the landing page: a read-only status page anyone on the network can open
without a password. It refreshes every five seconds and shows only the description, host, status,
latency, loss and status duration. It cannot add, edit, pause or delete a host, reset statistics or read
the outage log; those stay in the console. **Go to Console** asks for the password when needed.
`/view` is an alias that redirects to `/`.

## Tools

**Tools** is a page in the top bar that runs a ping or a traceroute on demand.

- **Ping** sends 1 to 20 packets to an address or hostname.
- **Traceroute** walks up to 30 hops.
- Output arrives a line at a time; search it or filter to replies or failures.
- At most four runs happen at once; a further request is refused until one finishes.
- Neither tool runs a shell command, so text such as `8.8.8.8 & whoami` is rejected as an address.

## Settings

**Settings** is a page in the top bar that changes monitoring without a restart:

- **Interval** — how often each host is pinged, at least 1 second.
- **Retry** — how often a suspect host is retried, at least 1 second.
- **Timeout** — how long to wait for a reply.
- **Failures before Down** — consecutive failures that mark a host down.
- **Warning above (ms)/(%)** — the latency and loss thresholds for the Warning state.

**Password** changes the administrator password. Every session is signed out afterwards, including
the one that made the change, and the page returns to the login form.

## Where the data lives

| What | Where |
|---|---|
| Program | `%ProgramFiles%\PingMonitor` |
| Database, settings, encrypted credentials | `%ProgramData%\PingMonitor` |
| Logs (rotating, 10 MB x 5) | `%ProgramData%\PingMonitor\logs` |
| Pre-upgrade database dumps | `%ProgramData%\PingMonitor\backup` |

The database listens only on `127.0.0.1`. Nothing is sent off the machine.

## Back up and restore

An upgrade takes a dump automatically before it changes anything. To take one by hand, in an elevated
PowerShell:

```powershell
& "$env:ProgramFiles\PingMonitor\PingMonitor\PingMonitor.exe" `
  --backup-database `
  --pg-dump "$env:ProgramFiles\PingMonitor\PostgreSQL\bin\pg_dump.exe" `
  --output "D:\backups\pingmonitor.dump"
```

The password comes from the encrypted configuration; it is never typed on the command line. Restoring
is a manual operation for an administrator: stop both services, use `pg_restore` from the bundled
PostgreSQL against the `pingmonitor` database with the superuser password kept in
`%ProgramData%\PingMonitor\config`, then start the services again. Keep the dump somewhere other than
the machine being monitored if the hardware itself is what you are protecting against.

## If something looks wrong

1. **Both services are running.**
   ```powershell
   Get-Service PingMonitor, PingMonitorDatabase
   ```
2. **The application reports ready.**
   ```powershell
   Invoke-RestMethod http://127.0.0.1:59698/healthz
   ```
   `status: ready` means the database and the engine are working. `degraded` names the half that is
   not (`database: false` or `engine: false`).
3. **Read the log.**
   ```powershell
   Get-Content "$env:ProgramData\PingMonitor\logs\service.log" -Tail 40
   ```
   Login, page and API failures are there, and host changes, imports and tool runs are recorded under
   `pingmonitor.audit`.
4. **Hosts show Down but they are up.** The host may block ICMP. Ping it from this machine with
   `ping.exe`; if that fails too, the host or a firewall is refusing ICMP, which PingMonitor cannot
   work around.
5. **The page says Offline.** The service may have stopped, or the browser lost the network. Check
   `Get-Service PingMonitor`, then reload.

## Reset the administrator password

On the host machine, in an elevated PowerShell, from the program folder:

```powershell
& "$env:ProgramFiles\PingMonitor\PingMonitor\PingMonitor.exe" --set-admin-password --password-file C:\temp\new-password.txt
```

Write the new password to that file first, then delete it. The developer equivalent is
`python -m scripts.create_admin` from `backend/`.

## Uninstall

Run **Uninstall PingMonitor** from the Start menu. It removes both services and the firewall rule and
asks whether to keep the monitoring history and settings. Choose **Yes** to keep them so a later
install finds them; only an explicit **No** deletes the data.

## Version 1 limits

- One administrator account, Windows only, IPv4 only.
- Plain HTTP on the local network. Do not expose the port to the internet.
- The executable is not code-signed, so SmartScreen warns on first run.
- No email, SMS or chat alerts; no SNMP, TCP or HTTP monitoring.
- Version 2 (probe samples, rollups, TCP/UDP, workers and rolling-window alert incidents) is designed
  but not available in 1.1.x; see `docs/PROBE-TELEMETRY-AND-ALERTING.md`.

## The PRD success criteria, checked

| # | Criterion | Where it is met |
|---|---|---|
| 1 | Install on Windows without installing a database or packages by hand | Setup bundles PostgreSQL, the runtime and the wrapper |
| 2 | Open the dashboard and sign in | `http://localhost:59698/`, password form |
| 3 | Add, edit and remove a host | The console's **Add Host** / **Edit** / **Delete** dialogs |
| 4 | Import 100 hosts from CSV or TSV in one step | **Import** pop-up, preview then one **Add** action |
| 5 | See live status and latency for all hosts | **Dashboard**, refreshed every second |
| 6 | See TX, RX, success and loss for any host | Host detail statistics for 1 h / 24 h / 7 d |
| 7 | Find when a host went down, recovered and for how long | **Logs**, with host, state and date filters |
| 8 | Run a ping and a traceroute from the dashboard | **Tools** page |
| 9 | Restart the computer and find monitoring running | Both services start automatically (checked on a clean VM as a release step) |
