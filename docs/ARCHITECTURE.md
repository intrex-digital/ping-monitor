# Architecture

This document describes **how** PingMonitor works. For what it does and why, see `PRD.md`.

## Stack

| Layer | Choice |
|---|---|
| Frontend | React, TypeScript, Vite |
| Styling | Tailwind CSS |
| Server state / routing | TanStack Query, React Router |
| Charts | Recharts |
| Backend | Python, FastAPI, Uvicorn |
| ICMP | Windows ICMP API (`iphlpapi.dll`) through `ctypes` |
| Database | PostgreSQL (bundled) |
| Data access / migrations | SQLAlchemy (async) with asyncpg, Alembic |
| Authentication | Local admin account, Argon2 password hash, session cookie |
| Packaging | PyInstaller, WinSW (service wrapper), Inno Setup (installer) |

## Overview

```
Browser (React UI)
   |  REST (commands, queries)     ^  WebSocket (live updates)
   v                               |
PingMonitor service (Python)
   |- API layer (FastAPI) ---- serves the built React files
   |- Services (hosts, import, stats, tools, auth)
   |- Monitor engine (scheduler -> pingers -> state tracker -> writer)
   |        |
   |        v
   |   Windows ICMP API  --->  Monitored hosts
   v
PingMonitorDB service (PostgreSQL, 127.0.0.1 only)
```

The backend is one process that serves the API, the web UI and the monitoring engine. Node.js is needed only to build the UI, not on the installed machine.

## Windows Services

| Service | Runs as | Notes |
|---|---|---|
| `PingMonitorDB` | `NetworkService` | PostgreSQL on port 15432, or the next free port |
| `PingMonitor` | `LocalService` | Depends on `PingMonitorDB` |

Both start automatically and restart on failure. A desktop shortcut opens the dashboard in the default browser.

## Monitor Engine

1. **Scheduler** spreads pings across the interval, so 500 hosts do not fire at once.
2. **Pingers** call the ICMP API from a bounded thread pool (default 256 workers). Default timeout is 1 second.
3. **State tracker** keeps each host's current state in memory:
   - `Up -> Suspect` after one failure. The host is then retried every 2 seconds.
   - `Suspect -> Down` after 3 consecutive failures.
   - `Suspect` or `Down` -> `Up` after one successful reply.
4. **Writer** inserts results in batches once per second.
5. **Publisher** sends changes to connected browsers once per second.

The faster retry keeps failure detection within the 15-second target. `Suspect` is internal and shows as Up.

Hostnames are resolved before pinging and cached for 5 minutes. A resolution failure is recorded as a failed ping with its reason. Version 1 supports IPv4.

## Network Tools

- **Ping:** same ICMP module as the monitor, with a limited packet count.
- **Traceroute:** ICMP requests with TTL 1, 2, 3 and so on, up to 30 hops.
- Results stream to the browser, where they can be searched and filtered.

Neither tool runs shell commands.

## Database

| Table | Contents | Retention |
|---|---|---|
| `hosts` | Name, address, group, notes, enabled | Until removed |
| `ping_results` | Host, time, round-trip time, result code | 7 days |
| `ping_hourly` | Sent, received, min, sum and max latency per host | 1 year |
| `status_events` | Host, Down time, recovery time | 1 year |
| `users`, `sessions` | Administrator and logins | Sessions expire |
| `settings` | Interval, timeout, thresholds | Permanent |

- `ping_results` is partitioned by day. Old data is removed by dropping partitions.
- At 500 hosts and 5 seconds there are about 8.6 million rows a day, or roughly 5 GB for 7 days (estimate).
- TX is the number sent, RX the number of replies. Loss % = (TX - RX) / TX x 100.
- Average latency is the sum of reply times divided by RX.
- Times are stored in UTC and shown in local time.

## API

| Method and path | Purpose |
|---|---|
| `POST /api/auth/login`, `/logout` | Sign in and out |
| `GET, POST /api/hosts` | List and add hosts |
| `PATCH, DELETE /api/hosts/{id}` | Edit, pause, remove |
| `POST /api/hosts/import/preview` | Validate a CSV or TSV file |
| `POST /api/hosts/import` | Import the valid rows |
| `GET /api/hosts/{id}/stats` | TX, RX, loss, latency for a time range |
| `GET /api/events` | Up/down log with filters |
| `POST /api/tools/ping`, `/traceroute` | Start a network tool |
| `WS /api/live` | Live status and tool output |

## Installer Flow

1. Check Windows version, disk space and administrator rights.
2. Ask for IP address (optional), port (default 59698) and admin password.
3. Check that the port is free.
4. Copy the application and PostgreSQL binaries to `Program Files`.
5. Initialise the database in `ProgramData`, with a random password.
6. Run migrations and create the admin account.
7. Register and start both services.
8. Add a firewall rule for the web port and create the shortcut.

**Address setting:** if blank, listen on `0.0.0.0` and show the machine's current IP as the link. If entered, listen on that address and on `127.0.0.1`.

**Upgrade and uninstall:** upgrades back up the database before migrating. Uninstall asks whether to keep the data.

## Security

- All API and WebSocket calls require a valid session, except login.
- Cookies are `HttpOnly` and `SameSite=Strict`. The WebSocket also checks `Origin`.
- Repeated failed logins are slowed down.
- The database password is encrypted with Windows DPAPI, and the config file has restricted permissions.
- The web UI uses plain HTTP in version 1, so use it only on a trusted network. HTTPS should follow.

## Folder Structure

```
pingmonitor/
|- backend/
|  |- app/
|  |  |- api/            # routes and WebSocket
|  |  |- services/       # business logic
|  |  |- repositories/   # database queries
|  |  |- monitor/        # scheduler, state tracker, writer
|  |  |- network/        # ICMP, traceroute, DNS
|  |  |- models/         # database models
|  |  |- schemas/        # request and response types
|  |  |- core/           # config, security, logging
|  |  `- main.py
|  |- migrations/
|  `- tests/
|- frontend/
|  `- src/
|     |- app/            # routing and providers
|     |- components/     # reusable UI
|     |- features/       # auth, dashboard, hosts, import, logs, tools
|     |- services/       # API and WebSocket clients
|     |- lib/
|     |- types/
|     `- utils/
|- installer/            # Inno Setup, service definitions, scripts
`- docs/                 # PRD.md, ARCHITECTURE.md
```

## Architectural Rules

- UI components do not call the API directly. They use `services/` through feature hooks.
- API routes contain no business logic.
- Only `repositories/` accesses the database.
- Only `network/` calls Windows networking APIs.
- The monitor engine works without any browser open.
- A slow or unavailable database must not stop pinging. Results are buffered up to a fixed limit, and dropped data is logged.
- All input is validated on the server.
- Every database change goes through a migration.
- The network layer sits behind an interface, so tests can use a fake pinger.

## Testing

- Unit tests: state changes, statistics, CSV and TSV parsing.
- Integration tests: API with a real PostgreSQL instance.
- Load test: 500 simulated hosts at a 5-second interval.
- Installer test: clean Windows machine, reboot, upgrade and uninstall.
