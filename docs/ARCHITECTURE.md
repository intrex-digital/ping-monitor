# Architecture

This document describes **how** PulseMonitor works. For what it does and why, see `PRD.md`.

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
PulseMonitor service (Python, LocalService)
   |- HTTP edge (Host/Origin guard, security headers)
   |- API layer (FastAPI) ---- serves the built React files
   |- Services (hosts, import, stats, tools, auth, audit log)
   |- Monitor engine (scheduler -> pingers -> state tracker -> writer)
   |        |
   |        v
   |   Windows ICMP API  --->  Monitored hosts
   v
PulseMonitorDatabase service (PostgreSQL, 127.0.0.1 only, LocalService)
```

The backend is one process that serves the API, the web UI and the monitoring engine. Node.js is
needed only to build the UI, not on the installed machine.

The UI is a single-page application with a shared, grouped navigation menu:

| Route | Session | Purpose |
|---|---|---|
| `/` | none | Public read-only status page; **Go to Console** |
| `/console` | signed in | Legacy host grid and host/import workflows |
| `/targets` | signed in | Canonical target configuration, state, history and service checks |
| `/inventory` | signed in | Sites, groups, memberships and legacy subnet/reservation utilities |
| `/alerts` | signed in | Alert rules, incidents, maintenance windows and target dependencies |
| `/logs` | signed in | Host and target history |
| `/reports` | signed in | Scheduled and on-demand reports |
| `/observability` | signed in | SNMP, syslog and observability rules |
| `/ipam` | signed in | Prefixes, address lookup, assignments, customers and IPAM operations |
| `/configuration` | signed in | Configuration backups and managed agents |
| `/topology` | signed in | Probe workers and topology |
| `/automation` | signed in | API tokens, exports and IPv6-ready APIs |
| `/users` | administrator | User lifecycle, site assignments, TOTP and directory configuration |
| `/hardening` | signed in | Hardening status and backup workflows |
| `/settings` | signed in | Monitoring, lookup, security and notification settings |
| `/tools` | signed in | On-demand network tools and diagnostics |
| `/docs` | signed in | In-app English and Bengali documentation |
| `/view` | none | Redirect to `/` |
| `/login` | none | Sign in |

The signed-in top bar groups these routes and shows the live indicator, account and sign-out action.
The Users link is hidden for non-administrators, and its API is administrator-only. Session-protected
pages use the authenticated live WebSocket; the public page polls `GET /api/view` and does not open
that socket. The Console's legacy host workflows remain available alongside canonical target
management; `targets.legacy_host_id` is the explicit bridge between them.

## Windows services

| Service | Host | Runs as | Notes |
|---|---|---|---|
| `PulseMonitorDatabase` | WinSW 2.14.2 | `LocalService` | PostgreSQL, `127.0.0.1` on 15432 or the next free port |
| `PulseMonitor` | WinSW 2.14.2 | `LocalService` | Depends on `PulseMonitorDatabase` |

Both start automatically and restart on failure. A desktop shortcut opens the dashboard in the default
browser. The database is a child of the wrapper rather than a PostgreSQL service because PostgreSQL 16
removed the built-in Windows service entry point and refuses to start under an administrative token
(ADR-012).

The dashboard listens on the configured address. When that address is not a wildcard, the process also
listens on `127.0.0.1` through a second socket on the same Uvicorn server, so `localhost` works from the
machine itself (ADR-014).

## Monitor engine

1. **Scheduler** spreads pings across the interval, so 500 hosts do not fire at once.
2. **Pingers** call the ICMP API from a bounded thread pool (default 256 workers). Default timeout is 1 second.
3. **State tracker** keeps each host's current state in memory:
   - `Up -> Suspect` after one failure. The host is then retried every 2 seconds.
   - `Suspect -> Down` after 3 consecutive failures.
   - `Suspect` or `Down` -> `Up` after one successful reply.
   It also keeps a five-minute window of results per host, which is what the loss-based warning uses.
4. **Writer** inserts results in batches once per second; the batch is filtered against the hosts that
   still exist, so a host deleted mid-ping cannot wedge the queue.
5. **Publisher** sends a complete snapshot to connected browsers once per second, and only while
   someone is connected.

The faster retry keeps failure detection within the 15-second target. `Suspect` is internal and shows
as Up. A host removed from the list leaves the tracker and its queued results are dropped.

Hostnames are resolved before pinging and cached for 5 minutes. A resolution failure is recorded as a
failed ping with its reason. Version 1 supports IPv4.

### Version 2: probe workers, samples and alerts

The v2 scheduler, local worker, lease manager, ICMP/TCP/UDP protocol executors, ingestion/rollup
builder, alert evaluator, target/incident API/UI and maintenance/shadow tooling run in the service.
The target runner is the source of current state for linked Console hosts and the public view. In
compatibility/shadow mode the legacy runner remains active for legacy telemetry; setting
`PINGMONITOR_V2_RUNTIME=1` disables that runner. The migration and cutover procedure, including the
required backfill and shadow validation, is in
[`PROBE-TELEMETRY-AND-ALERTING.md`](PROBE-TELEMETRY-AND-ALERTING.md) and
[`RELEASING.md`](RELEASING.md).

The pipeline separates four responsibilities:

1. **Scheduler** — due `(target, worker)` jobs from per-target `interval_ms`, with jitter, a bounded
   concurrency cap and a `probe_leases` row so two workers cannot probe one target.
2. **Probe workers** — ICMP, TCP-connect and bounded UDP, each strictly bounded by `timeout_ms`; one
   local worker in the first implementation, more later.
3. **Ingestion** — a batch writer appends `probe_samples`, upserts the affected `probe_rollups_1m`,
   updates `target_states` and appends `target_health_events` in one transaction.
4. **Alert evaluator** — evaluates rules on a configurable interval (2 s by default, bounded to
   2–60 s) over rolling raw/rollup windows. Samples, baselines, maintenance windows, flap counts,
   rule states and open incidents are batch-loaded per pass; durable trigger/clear timers,
   maintenance and dependency suppression open and resolve `alert_incidents`.

`PINGMONITOR_EVALUATION_INTERVAL_SECONDS` configures the evaluator interval. The authenticated
`GET /api/operational` endpoint reports probe backlog/in-flight work, evaluation timing, ingestion
queue/drop/flush status and retention status. Retention runs at startup and daily, with a five-minute
retry after failure; raw partitions are retained until one-minute rollup sent counts cover the raw
sample count.

`targets` is canonical for monitor configuration. The physical `hosts` table remains the stable ID
surface for `/api/hosts` and legacy history; `targets.legacy_host_id` explicitly maps each compatible
target to its host. IDs are not assumed to match. Backfill, history reads and parity checks use that
mapping. Legacy telemetry tables may be archived after verified cutover; `hosts` itself is retained
(ADR-052).

## Network tools and diagnostics

The Tools page uses the authenticated `/api/tools/*` API. Available tools include ping, traceroute,
pathping, DNS/NS/MX lookups, MAC vendor lookup, SNTP, bounded TCP port scan, IP lookup, server egress
discovery, IP blacklist checks, domain RDAP/WHOIS and BGP views. Long-running calls return
`202 {run_id}` and publish progress over the live channel; they do not invoke shell commands. The
service caps concurrent runs at four and retains bounded, process-local snapshots for recovery after
reconnects. A run snapshot and its live events are visible only to the user who started it.

Lookup status reports which sources are enabled. Public outbound lookups are gated by configuration;
local-network tools remain available subject to their per-tool policy. MTR, PMTUD and TCP path
diagnostics use `/api/diagnostics/*` and persisted diagnostic history rather than the ephemeral tool
run stream. Target and inventory pages link into Tools with target values prefilled.

## Database

| Table | Contents | Retention |
|---|---|---|
| `hosts` | Name, address, group, notes, enabled | Until removed |
| `ping_results` | Host, time, round-trip time, result code | 7 days |
| `ping_hourly` | Sent, received, min, sum and max latency per host | 1 year |
| `status_events` | Host, Down time, recovery time | 1 year |
| `users`, `sessions` | Administrator and logins | Sessions expire |
| `settings` | Interval, timeout, thresholds | Permanent |

- `ping_results` is partitioned by day. Old data is removed by dropping partitions, after the day has
  been summarised into `ping_hourly`.
- At 500 hosts and 5 seconds there are about 8.6 million rows a day, or roughly 5 GB for 7 days
  (estimate). The API's longest window is 7 days, which is why `ping_hourly` is retained for future
  reporting but is not read yet.
- TX is the number sent, RX the number of replies. Loss % = (TX - RX) / TX x 100.
- Average latency is the sum of reply times divided by RX.
- A latency chart is aggregated into at most 300 buckets over the selected window, so a 24-hour or
  7-day chart covers the whole window rather than the newest few minutes.
- Times are stored in UTC and shown in local time.

### Version 2 tables

| Table | Contents | Retention |
|---|---|---|
| `targets` | Canonical target configuration (protocol, port, interval, tags, site…) | Until removed |
| `probe_workers` | Vantage points and heartbeats | Until removed |
| `probe_samples` | Immutable raw probes, daily partitions | 14 days |
| `probe_rollups_1m` | Loss/latency/jitter/percentiles per minute | 90 days |
| `probe_rollups_1h` | Same per hour, sealed from raw | 2 years |
| `target_states` | Current health, streak and flap count | Current row per worker |
| `target_health_events` | State transitions for flapping and history | 1 year |
| `alert_rules`, `alert_rule_states` | Rule definitions and trigger/clear timers | Until removed / current |
| `alert_incidents` | Firing and resolved incidents | 2 years |
| `notification_outbox` (0007) | Auditable notification payloads, channels and status | 90 days |
| `alert_incidents` lifecycle fields (0007) | Dedup/group/ack/escalation/recovery state | 2 years |
| `maintenance_windows`, `target_dependencies` | Noise control | Until removed |
| `target_baselines` | 7-day median used by latency rules | Current |
| `probe_leases` | Duplicate-probe prevention | Expired rows pruned |
| `service_checks` | Per-target HTTP, DNS, SMTP, TLS and domain-check configuration | Until removed |
| `service_check_results` | Scheduled/on-demand check outcomes and bounded details | 90 days |
| `service_check_rollups` | Hourly service-check counts and duration aggregates | 90 days |

### Planned path diagnostics

`PATH-DIAGNOSTICS.md` (ADR-026…029) adds separate diagnostic tables so MTR/PMTUD history does not
enter the high-frequency sample stream:

| Table | Contents | Retention |
|---|---|---|
| `trace_runs` | MTR/PMTUD run metadata, protocol, port, packet size, path hash, status | 90 days |
| `trace_hops` | Per-hop responders, ASN/DNS, sent/received/loss, RTT and jitter | 90 days |
| `diagnostic_jobs` | Interactive/scheduled job queue, requester, parameters, summary | 90 days |

Interactive runs use a separate bounded queue from the scheduled ping/path work. Raw socket/TTL
capability stays in the probe worker; the API only enqueues and reads results.

Raw sample volume at 500 targets and 5 s is ~8.6 M/day; the tiered retention and capacity estimate are
in the design document.

## API

| Method and path | Purpose |
|---|---|
| `POST /api/auth/login`, `/logout` | Sign in and out |
| `GET /api/auth/session` | Who is signed in |
| `GET, POST /api/hosts` | List and add hosts |
| `PATCH, DELETE /api/hosts/{id}` | Edit, pause, remove |
| `GET /api/hosts/import/sample` | Download the sample CSV |
| `POST /api/hosts/import/preview` | Validate a CSV or TSV file (2 MB, 2,000 rows) |
| `POST /api/hosts/import` | Import the valid rows |
| `GET /api/hosts/{id}/statistics` | TX, RX, loss, latency and chart points for a range |
| `GET /api/events` | Up/down log with host, state and date filters |
| `POST /api/tools/*` | Start a network tool; `202 {run_id}` and retained snapshots from `/api/tools/runs/{run_id}` |
| `GET /api/tools/status` | Lookup source enablement and availability |
| `GET, PUT /api/settings` | Read and change the monitor settings (interval at least 1 s) |
| `POST /api/settings/password` | Change the administrator password |
| `GET /api/monitoring/status`, `POST /start`, `/stop` | Inspect and toggle the background monitor engine |
| `WS /api/live` | Scoped live status and run-owner-only tool output |
| `GET /api/health` | Session-protected API health |
| `GET /api/operational` | Session-protected probe, ingestion, service-check and retention metrics |
| `/api/service-checks` | Authenticated service-check configuration, execution, results and rollups |
| `/api/phase11/*` | Administrator-only user, TOTP and directory management |
| `GET /healthz` | Loopback-only readiness: database and engine |

The version 2 API also includes target, inventory, IPAM, report, alert, observability, configuration,
topology, automation and hardening routes. Service failures and expiry warnings create shared alert
incidents and notification-outbox entries. `/api/hosts` remains a compatibility surface. Path
diagnostics use `/api/diagnostics/*` and persisted target trace history. Inventory groups belong to
one site and can contain multiple targets; site/group and group/target membership is managed through
transactional replacement endpoints. The site diagram combines these relationships with current target
status. Inventory site hierarchy scopes ORM-backed reads and writes for operators and viewers: assigned
sites include descendants, resources without a site remain visible, and no assignments means
unrestricted access. Administrators are unrestricted. See `PROBE-TELEMETRY-AND-ALERTING.md` and
`PATH-DIAGNOSTICS.md`.

## HTTP edge

`app/core/http_guard.py` runs before every route and socket:

- `Host` must be an IP literal, `localhost`, the configured address or this machine's name, on the
  configured port. A DNS-rebinding name is refused with `400`.
- `Origin`, when present, must match the request host for `POST`, `PUT`, `PATCH` and `DELETE`.
- Every response carries `Content-Security-Policy`, `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and a restrictive `Permissions-Policy`.
- `/api/docs` and `/api/openapi.json` exist only when `PINGMONITOR_ENABLE_DOCS` is set (development).
- An unknown `/api/*` path answers JSON `404`; it is never the single-page app.

## Installer flow

1. Check Windows version and administrator rights; Inno checks disk space before copying.
2. Ask for an IPv4 address (a local one, `127.0.0.1`, or `0.0.0.0`), the port (default 59698) and an
   administrator password of at least 12 characters. Both the address and the port are validated
   before the page is accepted. An unattended install supplies the same values as `/ADDRESS=`,
   `/PORT=` and `/PASSFILE=`; the pages are skipped but the checks still run.
3. On an upgrade: stop both services and dump the database first, through
   `PulseMonitor.exe --backup-database`, which reads the password from the encrypted configuration.
4. Copy the application and PostgreSQL binaries to `Program Files`.
5. Initialise the database in `ProgramData` **as `LocalService`** with a generated password, create the
   `pingmonitor` role and `pingmonitor` database, store the connection string under machine-scope
   DPAPI, and apply migrations. PostgreSQL requires the cluster to be created by the account that runs
   the server, so `initdb` runs through a one-shot Scheduled Task under that account (ADR-015).
6. Set the administrator password.
7. Register both services as `LocalService` with an automatic start, open the firewall port (skipped
   when the dashboard is loopback-only), and wait for `/healthz` to report `ready`.
8. Add the shortcuts.

A failure at any step stops the installer, shows the tail of the relevant log, removes the services it
had registered, and rolls the files back. A failure is never reported as success.

**Address setting:** the wizard requires a valid local IPv4 address or `0.0.0.0` (ADR-014). When a
specific address is entered the process also listens on `127.0.0.1`.

**Upgrade and uninstall:** upgrades back up the database before replacing files. The uninstaller removes
both services and the firewall rule, and asks whether to keep the data; only an explicit **No** deletes
it.

## Security

- API and WebSocket calls require a valid session except signing in, public status (`/api/view`) and
  the loopback-only readiness probe.
- Cookies are `HttpOnly` and `SameSite=Strict`. The WebSocket also checks `Origin`.
- Administrators manage users and directory configuration; viewers are read-only; operator/viewer
  resource reads are filtered by assigned site scope. Tool-run snapshots and events are owner-only.
- Repeated failed logins are slowed down and then blocked; every attempt is written to the audit log.
- Login, logout, password changes, host changes, imports and tool runs are recorded with time and
  source address under the `pulsemonitor.audit` logger. Secrets are never recorded.
- The database password is encrypted with Windows DPAPI, the configuration folder is restricted to
  administrators and the service account, and no plaintext password file is left behind.
- External service checks remain disabled unless `PINGMONITOR_EXTERNAL_LOOKUPS=1`; domain registration
  checks additionally require `PINGMONITOR_RDAP_LOOKUPS=1`. Private/loopback IP targets can be checked
  without enabling public egress. HTTP response size, redirects, timeout, headers and request body are
  bounded; cross-origin redirects do not forward authorization or cookie headers. HTTP credentials and
  SMTP passwords use environment-variable references, not plaintext values in the database.
- SMTP checks establish the connection, issue EHLO, optionally negotiate STARTTLS/authenticate, and
  never send mail. TLS checks verify the certificate chain and hostname by default.
- The service log rotates at 10 MB with five files kept.
- TLS is enabled by default and can use configured certificate/key files; local development and
  explicit `PINGMONITOR_TLS=0` deployments can use plain HTTP. Protect plain-HTTP deployments to
  trusted networks.

## Folder structure

```
pingmonitor/
|- backend/
|  |- app/
|  |  |- api/            # routes and WebSocket
|  |  |- services/       # business logic
|  |  |- repositories/   # database queries
|  |  |- monitor/        # scheduler, probe worker, leases, state tracker, writer
|  |  |- network/        # ICMP, TCP, UDP, DNS, traceroute; proposed lookup/ clients and data readers
|  |  |- models/         # database models
|  |  |- schemas/        # request and response types
|  |  |- core/           # config, security, logging, HTTP guard, audit
|  |  `- main.py
|  |- migrations/
|  `- tests/
|- frontend/
|  `- src/
|     |- app/            # routing and providers
|     |- components/     # reusable UI
|     |- features/       # console, targets, inventory, alerts, reports, IPAM, and system modules
|     |- services/       # API and WebSocket clients
|     |- lib/
|     |- types/
|     `- utils/
|- installer/            # Inno Setup, service definitions, scripts
|- .github/workflows/    # CI: backend, frontend, end-to-end, audit
`- docs/                 # PRD.md, ARCHITECTURE.md
```

## Architectural rules

- UI components do not call the API directly. They use `services/` through feature hooks.
- API routes contain no business logic.
- Database access currently lives in service code and selected repositories; keep SQLAlchemy work out
  of route handlers and use shared request dependencies for authentication and resource scope.
- Only `network/` calls Windows networking APIs.
- The monitor engine works without any browser open.
- A slow or unavailable database must not stop pinging. Results are buffered up to a fixed limit, and
  dropped data is logged. If the database is down at start up the dashboard still starts, and the
  engine retries in the background until it can load its hosts.
- All input is validated on the server.
- Every database change goes through a migration.
- The network layer sits behind an interface, so tests can use a fake pinger.

## Testing

- Unit tests: state changes, statistics, CSV and TSV parsing, the HTTP guard, settings limits.
- Integration tests: API and repositories with a real PostgreSQL; skipped when none is reachable.
- End-to-end: `backend/scripts/qa_smoke.py` drives a running application over HTTP and the WebSocket,
  and runs in CI against PostgreSQL.
- The backend suite runs with no database (`pytest`), and CI also runs it with one.
- Load test: 500 simulated hosts at a 5-second interval (`scripts/benchmark_ping.py`).
- Installer test: compile in CI; a clean Windows machine is still a manual release check
  (`docs/RELEASING.md`).

## Known limits

- Tool-run recovery is bounded and process-local: it does not survive a service restart and is not
  shared across multiple application workers.
- Site scopes are enforced for ORM-backed request operations. Any future raw SQL or background
  workflow that returns user-visible site data must apply the same visibility policy explicitly.
- Deployment-specific TLS certificates, outbound lookup availability and PostgreSQL-backed
  integration tests depend on the local installation environment.
