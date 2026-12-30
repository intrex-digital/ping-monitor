# PulseMonitor

**Self-hosted Windows network monitoring, path diagnostics, and lookup suite.**

PulseMonitor runs continuous ICMP monitoring as a native Windows service, stores telemetry in a bundled PostgreSQL 17 database, and serves a real-time HTTPS web console with live WebSocket updates, outage history, incident tracking, and 15 built-in network diagnostic and lookup tools.

---

## Key Capabilities

### Real-Time Monitoring & Operations
- **Live Operator Console (`/console`):** Real-time WebSocket host grid (`UP`, `DOWN`, `PAUSED`, `WAITING`), latency, 10-minute/total loss counters, status duration stopwatch, multi-device **Add host** (`Add more` batch entry), CSV/TSV bulk import (up to 2,000 rows with preview), export, and per-host statistics (`1h`, `24h`, `7d`).
- **Read-Only Public Status Page (`/`):** Unauthenticated, auto-refreshing status board for wall displays and NOC screens.
- **Version 2 Targets & Telemetry (`/targets` & `/alerts`):** Multi-protocol target definitions (`ICMP`, `TCP`, `UDP`), per-target intervals/timeouts/DSCP/DF settings, **Pick from Console device list** quick-fill, 1-minute & 1-hour latency rollups (avg / p95), firing incident tracking with acknowledgement, and maintenance/dependency suppression.
- **Outage Logs (`/logs`):** Filterable open/closed outage timeline with exact timestamps and durations.
- **Bilingual In-App Manual (`/docs`):** Built-in English and Bangla documentation with printable PDF support.

### 15 Integrated Network & Lookup Tools (`/tools`)
Organized into a dynamic grouped tool switcher with live streaming output, KPI summary cards, recent runs strip, Copy JSON / Export CSV actions, and cross-tool pivots (`IP`, `Ping`, `DNS`, `Graph ASxxxx`):

| Category | Tools | Highlights & Mechanisms |
|---|---|---|
| **Connectivity** | **Ping**, **Traceroute**, **Pathping**, **Path diagnostics** | Native Windows `IcmpSendEcho` via `ctypes` (no shell calls), per-hop loss & jitter bars, queued **MTR** (path hash, ASN, probable rate-limit detection), **PMTUD** (DF MTU discovery), and **TCP timing** (SYN-to-SYN-ACK). |
| **DNS & Mail** | **DNS lookup**, **MX lookup**, **NSLookup** | Wire-format UDP/TCP DNS client supporting `ALL`, `A`, `AAAA`, `MX`, `NS`, `TXT`, `CNAME`, `SOA`, `PTR`, `SRV`, `CAA`; full-packet compression pointer resolution; TTL caching; primary → secondary resolver fallback. |
| **Address & Routing** | **IP lookup**, **What is my IP**, **Domain Whois**, **BGP information**, **MAC vendor** | Local scope guard (private IPs never leave the host), **IPinfo.io** Lite & Free JSON, server egress discovery, **RDAP / port-43 WHOIS**, offline **GeoIP** & **IEEE OUI** (`MA-L`/`MA-M`/`MA-S`), RouteViews + RIPEstat **Prefixes/Peers** with ASN descriptions, and an interactive **BGP Propagation Graph** (`Graph v4`/`v6`) with hover tooltips. |
| **Time & Security** | **SNTP time check**, **Port scanner**, **IP blacklist** | Read-only SNTPv4 client across 10 curated NTP pool organizations (`pool.ntp.org`, Google, Cloudflare, Apple, Microsoft, NIST, Meta, Ubuntu, Debian, AWS) or configured server; bounded TCP connect scanner (up to 100 ports); DNS blocklist lookup for public IPv4 addresses. |

### Security & Architecture
- **HTTPS by Default:** Automatically generates and persists a 2048-bit RSA self-signed certificate in `%ProgramData%\PulseMonitor\certs` (or loads custom PEM files), with `Strict-Transport-Security` and `Secure` session cookies.
- **Air-Gapped Safe Defaults:** All external lookups (`DNS`, `MX`, `SNTP pools`, `IPinfo`, `RDAP`, `BGP`, `remote Port Scan`) are disabled by default until explicitly enabled in **Settings → Lookup tools**.
- **Encrypted Secrets:** Database connection strings and optional IPinfo.io API tokens are encrypted at rest with machine-scope Windows DPAPI.
- **Zero-Shell Network Layer:** ICMP, DNS, SNTP, WHOIS, and port scanning use bounded sockets and Windows APIs directly—never `cmd.exe`, `ping.exe`, or `nslookup.exe`.
- **Single-Binary Packaging:** Built with Vite + React 19 + Tailwind CSS + FastAPI + Uvicorn + PostgreSQL 17 + WinSW 2.14.2 into a self-contained installer (`PulseMonitor-Setup.exe`).

---

## Quick Start (End Users)

1. Download **`PulseMonitor-Setup.exe`** from the [latest GitHub release](../../releases/latest).
2. Right-click and choose **Run as administrator**.
3. Choose the bind address (`0.0.0.0` for LAN access or `127.0.0.1` for local-only) and web port (`59698` default). On a new installation, also create the first administrator username and password (at least 12 characters).
4. Open **`https://localhost:59698/`** and sign in with that username and password. If two-factor authentication is enabled for the account, enter its code on the next screen.

The installer configures two automatic `LocalService` Windows services—`PulseMonitor` and `PulseMonitorDatabase`—so monitoring continues without anyone signed in and across reboots. See [docs/USER-GUIDE.md](docs/USER-GUIDE.md) and [docs/RELEASING.md](docs/RELEASING.md) for upgrade, backup, and clean-VM checklists.

---

## Development Setup

### Prerequisites
| Tool | Version | Notes |
|---|---|---|
| **Python** | 3.12 (64-bit) | Use the 64-bit Python 3.12 interpreter for `backend\.venv`. |
| **Node.js & npm** | Node 22+ / npm 11+ | Required to build and test the React frontend. |
| **PostgreSQL** | 17 | Local portable instance on `127.0.0.1:15432` for dev/integration tests. |
| **Inno Setup** | 6.x | Required only when compiling `PulseMonitor-Setup.exe`. |

### Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

Run checks and start the API server:

```powershell
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m ruff format --check .
.\.venv\Scripts\python.exe -m mypy .

# Local dev server
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Create or reset the administrator password in development:

```powershell
.\.venv\Scripts\python.exe -m scripts.create_admin
```

### Frontend

```powershell
cd frontend
npm ci
npm run dev
```

Run checks and build:

```powershell
npm run lint
npm run typecheck
npm test
npm run build
```

### Building the Release Installer

```powershell
powershell -ExecutionPolicy Bypass -File installer/scripts/build-installer.ps1
```

Produces `installer/output/PulseMonitor-Setup.exe` (bundles the Vite UI, PyInstaller backend, PostgreSQL 17 `bin`/`lib`/`share`, WinSW, and Visual C++ x64 redistributable).

---

## Repository Layout

```text
backend/
  app/
    api/            # FastAPI routes & WebSocket (/api/tools, /api/hosts, /api/targets, ...)
    core/           # Config, DPAPI credentials, TLS, security, database, audit logging
    models/         # SQLAlchemy 2.x models (hosts, targets, telemetry, alerting, diagnostics)
    monitor/        # Probe engine, scheduler, state tracker, rollups, writer, live hub
    network/        # Windows ctypes ICMP, DNS RR wire client, SNTPv4, BGP, RDAP, IPinfo, OUI
    repositories/   # Async database access layer
    services/       # Business logic, lookup policy/rate-limiter, tool runners
  migrations/       # Alembic schema migrations
  scripts/          # Admin CLI, OUI/GeoIP builders, QA smoke & load tests
  tests/            # Unit, API, monitor, network, and PostgreSQL integration tests
frontend/
  src/
    app/            # Router, TopBar, AppLayout, session expiry guard
    components/     # Design-system primitives (Button, Card, Dialog, Input, Table, Badge)
    features/       # auth, dashboard, targets, alerts, history, tools, docs, settings, public
    services/       # Typed API & WebSocket clients
    types/          # TypeScript domain models
installer/
  scripts/          # PowerShell service, database, port/address, and release build scripts
  services/         # WinSW service definition & binary downloader
  pulsemonitor.iss   # Inno Setup 6 installer script
docs/               # Architecture, PRD, security, user guide, release notes, QA reports
```

---

## Operations & Service Commands

| Task | Command (elevated PowerShell) |
|---|---|
| Check services | `Get-Service PulseMonitor, PulseMonitorDatabase` |
| Readiness probe | `Invoke-RestMethod https://127.0.0.1:59698/healthz` |
| Tail service logs | `Get-Content "$env:ProgramData\PulseMonitor\logs\service.log" -Tail 40` |
| Backup database | `& "$env:ProgramFiles\PulseMonitor\PulseMonitor\PulseMonitor.exe" --backup-database --pg-dump "$env:ProgramFiles\PulseMonitor\PostgreSQL\bin\pg_dump.exe" --output "D:\backups\pingmonitor.dump"` |
| Reset admin password | `& "$env:ProgramFiles\PulseMonitor\PulseMonitor\PulseMonitor.exe" --set-admin-password --password-file C:\temp\new-password.txt` |

---

## Documentation Index

| Document | Topic |
|---|---|
| [docs/USER-GUIDE.md](docs/USER-GUIDE.md) | Installation, UI screens, tools, backup/restore, and troubleshooting |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System design, process model, and data flow |
| [docs/LOOKUP-TOOLS.md](docs/LOOKUP-TOOLS.md) | Lookup tools design, egress controls, and caching |
| [docs/PATH-DIAGNOSTICS.md](docs/PATH-DIAGNOSTICS.md) | MTR, PMTUD, and TCP timing design and bounds |
| [docs/PROBE-TELEMETRY-AND-ALERTING.md](docs/PROBE-TELEMETRY-AND-ALERTING.md) | Version 2 multi-protocol probing, rollups, and alerting |
| [docs/INCIDENT-LIFECYCLE.md](docs/INCIDENT-LIFECYCLE.md) | Deterministic incident deduplication, suppression, and outbox |
| [docs/SECURITY.md](docs/SECURITY.md) | Threat model, DPAPI encryption, TLS, and input validation |
| [docs/RELEASING.md](docs/RELEASING.md) | Release build pipeline and clean-VM verification checklist |
| [docs/DECISIONS.md](docs/DECISIONS.md) | Architecture Decision Records (`ADR-001` through `ADR-051+`) |
