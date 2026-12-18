# Product Requirements Document

## Product

**PingMonitor** (working name): a compact Windows application that monitors many hosts at once using ICMP ping, with a web dashboard.

## Problem

People who look after networks often check hosts with separate `ping` windows. This causes four problems:

- Watching many hosts at once is impractical.
- No history shows when a host went down or came back.
- Latency and packet loss are hard to compare across hosts.
- Monitoring stops when the window is closed or the computer restarts.

## Target Users

- Network and system administrators
- IT support teams
- Small and medium organisations and ISPs without a large monitoring platform

## Goal

Give one easy-to-install tool that continuously shows which hosts are up, how well they respond, and when they failed, without manual database or server setup.

## Core Features

### 1. Host management
- Add, edit and remove hosts.
- Each host has a name and an IP address or hostname. Group and notes are optional.
- Pause and resume monitoring per host.
- Reject invalid and duplicate addresses.

### 2. Bulk import
- Import hosts from CSV and TSV files.
- Preview before import, showing which rows are valid, duplicate or invalid.
- Provide a downloadable sample file.

### 3. Live monitoring
- Ping all active hosts concurrently using ICMP.
- Show each host's status (Up, Down, Warning, Paused) and current latency.
- Warning means high latency or packet loss over the last five minutes.
- Update the dashboard without a page refresh.
- Show a latency graph for each host over 1 hour, 24 hours or 7 days.

### 4. Ping statistics
- Packets sent (TX) and received (RX).
- Success rate and loss rate.
- Minimum, average and maximum latency.
- Selectable time range.

### 5. Up/down log
- Record every change between Up and Down, with date and time.
- Show how long each outage lasted.
- Filter by host, status and date range.

### 6. Network tools
- Run an on-demand ping or traceroute from the dashboard.
- Search and filter the results.

### 7. Web interface
- Modern, interactive and responsive.
- Search, sort and filter the host list.
- Accessible from the same computer and from other computers on the network.
- Protected by an administrator login.

### 8. Installation and background operation
- A single installer sets up the application, database and all required packages.
- The installer creates the database and its credentials.
- IP address setting: enter one of the host computer's own addresses, `127.0.0.1` for this computer
  only, or `0.0.0.0` for every interface. A specific address is also reachable as `localhost` on the
  machine itself.
- Port setting: default **59698**, or a user-defined port.
- Monitoring starts automatically with Windows and runs in the background, without anyone signing in.

### 9. Network lookup tools (proposed)
- Run on-demand IP Lookup (registration data and geolocation), Port Scanner, MAC Lookup, MX Lookup,
  SNTP Lookup, Domain Whois and BGP Information from the Tools page.
- Search and filter their results like the existing tools.
- Offline-capable lookups work on an air-gapped install; lookups that send data off the machine are
  opt-in and clearly labelled as external.

## MVP

- Windows installer with automatic database setup
- IP address and port configuration
- Automatic start in the background
- Administrator login
- Add, edit and remove hosts
- CSV and TSV import
- Live status and latency dashboard
- TX, RX, success rate and loss rate
- Up/down log
- On-demand ping and traceroute with filtering

**Later releases:** host groups, latency graphs over long periods, report export, configuration backup and restore.

## Out of Scope (version 1)

- Email, SMS or chat alerts
- SNMP, TCP port or HTTP monitoring
- Linux and macOS versions
- Mobile app
- Multiple user roles
- Monitoring from several locations
- Cloud-hosted service

## Version 2 Direction — Probe Telemetry and Alerting (Proposed)

This section is a documentation-first proposal; only the additive schema migration exists on `main`.
The product still runs the v1 engine and the v2 features are not available to users. The technical
design is in `PROBE-TELEMETRY-AND-ALERTING.md` and ADR-019…025.

### Goals

- Keep every raw probe sample for a short window, with 1-minute and 1-hour rollups for long-term trends.
- Support multiple vantage points (workers), starting with one local worker.
- Support ICMP, TCP-connect and bounded UDP probes with per-target interval/timeout and protocol options.
- Evaluate alerts over rolling windows with hysteresis, minimum sample counts, maintenance windows and
  dependency suppression.

### Functional requirements

1. **Targets.** A target has description, host or IP, site, subnet, tags, protocol (`icmp`, `tcp`,
   `udp`), port (for TCP/UDP), interval, timeout, payload size, DF flag, DSCP, DNS-check flag and an
   enabled flag. The console keeps add/edit/delete; the public view stays read-only.
2. **Workers.** A worker has a name, site/region, source address, status and heartbeat. The installed
   product starts with one local worker; the model allows more without changing the sample schema.
3. **Raw samples.** Every probe result is an immutable row: target, worker, timestamp, status
   (`ok`/`timeout`/`error`), RTT in microseconds, DNS lookup time, TTL, ICMP type/code and a bounded
   error detail. No updates; retention is the only delete.
4. **Rollups.** 1-minute and 1-hour buckets store sent/ok/loss, min/avg/p95/p99/max RTT, jitter and the
   longest loss streak. Long-range charts and trend queries read rollups, not raw rows.
5. **Live state.** Each target/worker has a current state (`up`, `degraded`, `down`, `unknown`), when it
   began, last RTT, current loss streak and a 1-hour flap count.
6. **Alerts.** Rules define a metric, comparison, threshold (plus an optional baseline multiplier for
   latency), window, minimum samples, clear window and severity. A firing/resolved incident records the
   target, worker, start, end, peak and whether it was suppressed. The starter rules are Down, loss
   warning/critical, latency degradation, high jitter and route flapping.
7. **Noise control.** A single failed probe must not page. Down requires five consecutive timeouts or
   the 95 %/30 s alternative; clear requires five consecutive replies. Loss thresholds use a 2-minute
   window; latency a 3-minute window; jitter a 2-minute window; flapping six transitions in an hour.
8. **Maintenance and dependencies.** A maintenance window mutes incidents for a target or site. A
   downstream target is suppressed while an upstream dependency has a critical Down incident. Cycles
   are rejected.
9. **Retention.** Raw samples 14 days, 1-minute rollups 90 days, 1-hour rollups 2 years, health events
   1 year, by partition drop after rollups exist.
10. **Visibility.** The console gains Degraded/Unknown, alert incidents and a raw-sample/rollup target
    detail. The public page shows the four health states but no alert details.

### Version 2 measurable targets

- 500 targets at 5 s ingest without backlog; a slow target does not delay healthy targets.- A true 30-second outage opens exactly one Down incident within 15–20 s; one lost packet opens none.
- A 7-day chart uses 1-minute rollups and answers in under 300 ms.
- A database outage of 5 minutes does not stop probing; buffered samples are written on recovery or the
  drop counter is visible.
- Alert evaluation completes in under 5 s for 500 targets.

### Version 2 non-goals

Email/SMS/chat/webhook delivery, IPv6, SNMP/HTTP checks, multiple user roles and a remote-worker
enrollment UI remain out of scope for the first v2 implementation. TCP/UDP and multiple vantage points
move from “out of scope” to “version 2”, but are staged as described in the technical design.

## Path Diagnostics Direction — MTR, PMTUD and Enrichment (Proposed)

The technical design is in `PATH-DIAGNOSTICS.md` and ADR-026…029. This is additive to the v2 probe
program; the normal ping path and uptime metric are unchanged.

Goals:

- Trace a path with ICMP, UDP high-port or TCP-SYN probes.
- Run MTR-style repeated probes with per-hop loss, last/avg/best/worst RTT and jitter.
- Flag probable control-plane rate-limiting when a lossy hop is followed by a clean hop.
- Persist path hashes and hop responders so ECMP and route changes can be compared across runs.
- Run PMTUD with DF and record fragmentation-needed versus blackhole, plus TCP handshake timing.
- Enrich public hops with cached reverse DNS and ASN/org where enabled.
- Queue interactive diagnostics separately from ping work, with per-target/per-worker limits, audit
  and short deadlines.
- Automatically capture an MTR snapshot when a Down or quality incident opens, and annotate route
  change / MTU blackhole evidence.

Non-goals: packet capture, IPv6, and running the web/API process with raw-socket privileges. BGP
looking-glass data was a non-goal here; it is proposed as a separate lookup feature below
(superseded by ADR-046) and is not part of the path-diagnostics engine.

## Incident Lifecycle Direction (Proposed)

The canonical lifecycle is in `INCIDENT-LIFECYCLE.md` and ADR-035…038.

- One open incident per deterministic dedup key; matching evaluations update evidence, not duplicates.
- Suppressed downstream incidents retain history and link to the upstream parent.
- Multi-rule incidents share a 120-second group view while keeping rule-specific evidence.
- Clear hysteresis and flap counters resolve/escalate without incident churn.
- Acknowledge pauses durable tier escalation (0/10/25 min critical, 0/15/30 warning).
- Notifications are written to an auditable outbox with target, vantage, trigger values, links and
  quick actions; transport adapters are staged separately.

## Network Lookup Tools Direction (Proposed)

The research, data sources, quality-attribute scenarios, API contract, security controls and task plan
are in `LOOKUP-TOOLS.md` and ADR-039…047. This is a documentation-first proposal: no tools, schema or
installer data have changed yet, and the decisions await the owner's approval.

### Functional requirements

1. Every lookup runs on demand from the Tools page, requires a session, is bounded and is audited.
2. IP Lookup returns registration data, geolocation and ASN/org with named sources; a partial answer is
   still a result, with the failed source marked.
3. Port Scanner uses bounded TCP-connect probes, defaults to local networks, never uses raw sockets and
   reports open, closed or filtered ports.
4. MAC Lookup resolves the longest IEEE OUI prefix, including MA-L/MA-M/MA-S, and labels locally
   administered addresses.
5. MX Lookup returns priority, exchange and TTL per record through a small in-process DNS client, not a
   shell command.
6. SNTP Lookup reads offset, delay and stratum with a single UDP request and never changes the system clock.
7. Domain Whois returns registrar, dates, nameservers, status and abuse contact via RDAP with a bounded
   port-43 fallback.
8. BGP Information presents ASN Information, Graph v4/v6, Prefix v4/v6, Peer v4/v6 and Whois, using
   structured RouteViews/RDAP data and validated external links for the HE.net graphs.
9. External egress is disabled by default (`PINGMONITOR_EXTERNAL_LOOKUPS=0`); the UI states which tools
   are enabled and why a disabled tool cannot run. Offline-capable tools remain available.

### Measurable targets

- Any single lookup returns within 8 seconds, or a marked partial result; a failed third party never
  stops monitoring or another tool.
- A fifth concurrent tool run receives `429` with `Retry-After`, as for the existing tools.
- Invalid or oversized input is refused with `422` before any network call.
- A machine with no internet still installs, monitors and runs the offline-capable lookups.

### Non-goals

Packet capture, raw-socket SYN scans, UDP service scans, scraping/rendering HE.net HTML in the app,
automatic scanning of monitored hosts, alerts derived from lookups, new database tables and changing the
system clock.

## Success Criteria

A user should be able to:

1. Install the tool on Windows without installing a database or packages by hand.
2. Open the dashboard and sign in.
3. Add, edit and remove a host.
4. Import 100 hosts from a CSV or TSV file in one step.
5. See live status and latency for all hosts.
6. See TX, RX, success rate and loss rate for any host.
7. Find when a host went down, when it recovered and how long it was down.
8. Run a ping and a traceroute from the dashboard.
9. Restart the computer and find monitoring already running.

### Measurable targets
- Installation finishes in under 10 minutes.
- A host failure appears on the dashboard within 15 seconds.
- 500 hosts can be monitored at a 5-second interval.

## Constraints

- **Platform:** Windows
- **Backend:** Python
- **Web UI:** React, TypeScript, Vite, Tailwind CSS
- **Database:** PostgreSQL
- **Protocol:** ICMP in version 1; ICMP, TCP-connect and bounded UDP are proposed for version 2.

## Assumptions to Confirm

| Item | Assumed value |
|---|---|
| Number of hosts | Up to 500 |
| Ping interval | 5 seconds, configurable |
| Host marked Down | After 3 consecutive failed pings |
| Detailed ping data kept | 7 days, then hourly summaries |
| Up/down log kept | 1 year |
| Login | One administrator account |
| Supported Windows | Windows 10, 11 and Server 2019 or later |

Hosts that block ICMP will show as Down even if they are working.
