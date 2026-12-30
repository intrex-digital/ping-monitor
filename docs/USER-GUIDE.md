# PulseMonitor User Guide

This guide covers how to install, configure, and operate **PulseMonitor**. For product goals see [PRD.md](PRD.md); for internal architecture see [ARCHITECTURE.md](ARCHITECTURE.md); for lookup tool security boundaries see [LOOKUP-TOOLS.md](LOOKUP-TOOLS.md), and for the IPAM data model see [IPAM-DESIGN.md](IPAM-DESIGN.md).

## Install

1. Run **PulseMonitor-Setup.exe** as administrator.
   Windows SmartScreen may warn because the installer is not code-signed yet: choose **More info**, then **Run anyway**.
2. Choose the address the dashboard should listen on:
   - `0.0.0.0` — every network interface, so other machines on the LAN can open the dashboard.
   - `127.0.0.1` — this computer only.
   - one of this machine's own IPv4 addresses — reachable on that address from the network, and `localhost` locally.

   A typo or an address that does not belong to this machine is refused before anything is installed.
3. Choose the web port. The default is **59698**; setup refuses a port that is already in use.
4. On a new installation, choose the first administrator username and a password of at least 12 characters. Write both down; the reset command runs on the host machine only. Upgrades preserve the existing username.
5. Finish, then open **PulseMonitor** from the desktop or Start menu, or browse to `https://localhost:59698/`.

Setup creates the private PostgreSQL 17 database, generates a self-signed TLS certificate (`%ProgramData%\PulseMonitor\certs`), registers both Windows services (`PulseMonitor` and `PulseMonitorDatabase`), opens the firewall rule (for non-loopback installs), and verifies `/healthz` reports ready before finishing.

## Sign in & Top Bar

Enter the administrator username and password. If that account has two-factor authentication enabled, the next screen asks for its authenticator code; accounts without two-factor authentication go directly to the console. Sessions last 12 hours, and repeated failed sign-ins are rate-limited.

The top navigation bar provides:
- **Sections:** `Public`, `Console`, `Targets`, `Groups & sites`, `IP Address Management`, `Alerts`, `Reports`, `Logs`, `Observability`, `Docs`, `Settings`, `Tools`, and `Network utilities`
- **Theme toggle:** Light / Dark mode
- **Monitoring Service Toggle:** Live status badge (`Live` / `Service Off` / `Starting` / `Offline`) that lets you start or stop background monitoring without stopping the web UI.
- **Sign out:** Ends the active session.

## Console (`/console`)

The Console is the primary 1.x operator dashboard backed by the `hosts` table and the live WebSocket channel:
- **Grid columns:** Description / Host, Status (`UP`, `DOWN`, `PAUSED`, `WAITING`), Latency, Sent / Received / Loss %, Last 10M Sent / Received / Loss %, Status Duration, Time, and Actions (`Edit`, `Delete`, `Reset`).
- **+ Add Host (`HostFormDialog`):** Add a single device or click **Add more** to queue multiple devices (`Device #1`, `Device #2`, …) and submit them together.
- **Import:** Upload `.csv` or `.tsv` files (up to 2 MB / 2,000 rows) with `name,address` and optional `group,notes`. Previews valid, duplicate, and invalid rows before writing.
- **Export / Reset All Ping Stats:** Export the host list or clear counters across all hosts.
- **Host Detail:** Click any host description for 1h / 24h / 7d statistics, latency charts, and outage history.

## Targets (`/targets`) & Alerts (`/alerts`)

**Targets** is the Version 2 target inventory supporting `ICMP`, `TCP`, and `UDP` probes, per-target intervals/timeouts, payload size, DF flag, DSCP, site/subnet/tags, alert profiles (`default`, `clean`, `noisy`), and firing incident counts.

- **+ Add Target (`TargetFormDialog`):** Enter target details manually or use **Pick from Console device list** to auto-fill `Description`, `Host or IP`, and `Site` from an existing Console host.
- **Target Detail:** Click a target name to view live state, 1-minute / 1-hour rollups (Average & p95 RTT), raw samples, and firing incidents.
- **Path Diagnostics dependency:** Targets created here populate the target selector in **Tools → Path diagnostics** (`MTR`, `PMTUD`, `TCP timing`).
- **Host/target integration:** Console hosts are linked to canonical targets and receive target-runner state and telemetry. Console preserves the host ID and legacy history; configure protocol-specific options in the host editor or Targets. Standalone targets remain separate from Console hosts.

**Alerts (`/alerts`)** lists deduplicated `AlertIncident` records with `State` (`Firing`, `Resolved`, `All`), `Severity` (`Critical`, `Warning`), suppression status, and an **Acknowledge** action that pauses automatic escalation.

## Groups & sites

Add devices to **Targets** first; Console hosts can be selected while creating a target. In **Groups & sites**,
create a group and use **Manage** to add or remove target devices. Create a site and use its **Manage**
dialog to assign groups. A group can be unassigned or belong to one site; selecting it for another
site moves it. Use **Edit** to update names, descriptions, or a site's parent.

Select a site to view its groups and their target devices, including device state and latest latency.
Use the diagram and tree icons to switch views; the tree view shows nested groups. Device status is
refreshed from monitoring data about every 10 seconds. Before deleting a site, remove or move its
groups. Targets may be managed from more than one group.

## IP Address Management (`/ipam`)

IPAM is under **Manage → IP Address Management**. It has five workspaces: **Managed prefixes**,
**Address table**, **IANA reference**, **Lease monitoring**, and **Change history**. All IPAM API
routes require a signed-in session; viewer accounts can inspect data but are read-only.

### Register and organize prefixes

In **Managed prefixes**, add an IPv4 or IPv6 CIDR, a descriptive name, and a VRF. The form also
supports:

- Allocation source (`RIR delegated`, `ISP`, `Internal`, or `Other`) and a source/order reference.
- Active, reserved, or quarantine lifecycle status.
- A parent prefix to represent a delegated/child range, optional site, VLAN, description, and tags.
- Customer/downstream account, allocation and expiry dates.

Prefix networks are canonicalized on save. A child must be strictly contained in its parent, and
overlapping prefixes are rejected within the same VRF. Identical/private ranges can be tracked in
different VRFs. Prefix edits retain existing children and address assignments; an edit that would
exclude a child or recorded address is refused. A prefix cannot be deleted while it has children or
address records.

To subnet a prefix, choose **Subnet**, enter a name and a more-specific prefix length, then select
**Allocate first free subnet**. The first aligned, unused subnet is assigned as a child; allocation
is serialized per VRF to prevent concurrent reuse. For example, allocating `/24` subnets from
`10.20.0.0/16` chooses the first available `/24`. Record the downstream customer and allocation/lease
dates on the child as it is created. A `/32` IPv4 or `/128` IPv6 prefix cannot be subnetted further.

### Browse and record individual addresses

Choose **Addresses** on a managed prefix (or use the **Address table** workspace and select one).
Rows are generated from the prefix address range in bounded pages rather than stored one row per IP.
The total count is shown exactly, including for IPv6. **Find exact IP** accepts one address within
the selected prefix; it does not scan the entire prefix. The address state distinguishes free,
network, broadcast, reserved, DHCP, allocated, and monitoring-target-associated addresses.

Select **Record IP** or **Edit record** to store operational information for an address:

| Field | Use |
|---|---|
| Record name and address status | Identify the assignment and mark it allocated, reserved, or DHCP. |
| DNS / hostname, usage / service | Record the name and purpose of the address. |
| Device type, interface, MAC address | Identify the equipment and interface using it. |
| Owner, department, location | Record operational responsibility and placement. |
| Customer/downstream account, allocation date, expiry date | Track customer assignment and lease term independently of the containing prefix. |
| VLAN, site, monitoring target | Associate the address with existing network/site and monitoring inventory. |
| Ticket / reference, notes | Preserve change, reservation, and troubleshooting context. |
| Additional fields | Optional JSON object whose values must be strings; useful for organization-specific metadata. |

Use **Save IP record** to create or update the assignment, **Delete record** to remove only its
metadata, and **Export records** to download recorded assignments as CSV. Export includes recorded
addresses only, not the potentially enormous set of unassigned addresses. Removing a record makes
the address appear free again unless it is a network/broadcast address or matches a monitoring
target.

### Monitor leases and utilization

Open **Lease monitoring** to review prefix and individual-address leases approaching or past their
expiry date, plus subnet and address utilization warnings. Alerts are calculated from the registered
prefixes and address records when the workspace loads and refreshes once per minute while it remains
open; the feature does not poll RIR or ISP systems and does not probe network addresses.

The default settings warn 30 days before expiry and mark allocations critical at 7 days or less.
Subnet and recorded-address utilization warnings default to 80%. Administrators/operators can adjust
the four thresholds in the workspace: expiry values are 1–365 days (critical must not exceed
warning), and utilization values are 1–100%. Expired items are always critical. IPv4 usable capacity
excludes network/broadcast addresses except for `/31` point-to-point networks and `/32` host routes;
IPv6 capacity counts all addresses. Subnet capacity measures direct child prefix address space
against the parent, while address utilization counts recorded addresses directly associated with
that prefix. These are inventory metrics, not live reachability checks.

### Review the change history

The **Change history** workspace shows the latest 100 durable IPAM events, newest first, optionally
filtered to a prefix. It records prefix creation, updates and deletion; automatic subnet assignment;
address record creation, edits and deletion; and threshold changes. Each event stores the signed-in
actor, event time, object/prefix/address identifiers, and JSON before/after snapshots where relevant.
History remains available when a prefix is deleted. This activity log complements, but does not
replace, the general application log.

### IANA special-purpose reference

The **IANA reference** workspace displays IANA's official IPv4 and IPv6 special-purpose address
registries, including block name, RFC, allocation date, global reachability, forwarding, and
protocol-reservation flags. Search by prefix, name, or RFC. **Sync from IANA** explicitly fetches
both official CSV files and replaces the local snapshot only after both have been downloaded and
validated; a failed refresh preserves the previous snapshot.

This registry is reference data—not a list of organization-owned prefixes or complete RIR
allocations—and its entries are not automatically added to Managed prefixes. IPAM never probes
every address in a prefix and never materializes every address into the database. Quick subnet
calculations and legacy reservations are available on the separate **Network utilities** page.

## Logs (`/logs`) & Public Status (`/`)

- **Logs (`/logs`):** Lists outage history (`Open` / `Closed`) with Host and State filters, timestamps, and durations.
- **Public Status (`/` or `/view`):** Read-only page requiring no login. Select a site to view its groups, device states, and latest latencies; use the diagram and tree icons to switch views.

## Network utilities (`/network-utilities`)

This page keeps quick operational utilities separate from **Groups & sites**, which is dedicated to
site and group management. Use **Open network diagnostics** to switch to the `/tools` workspace:

- **IPAM quick tools:** Calculate subnet ranges, inspect allocations, and import/export or manage legacy reservations. Use **IP Address Management** for managed prefixes and address inventory.
- **Subnet discovery:** Run a bounded ICMP or TCP sweep, review responsive devices, and add discovered devices as targets.
- **Wake-on-LAN:** Send a magic packet to a MAC address on an authorized subnet.
- **Mail health:** Check SPF, DKIM, DMARC, and optional source-IP blocklists for a domain.

## Network Tools (`/tools`)

The **Tools** workspace features a grouped tool switcher (searchable sidebar on desktop; search and
category filtering on mobile), a **Recent** runs strip, KPI summary cards, **Copy JSON** / **Export
CSV** / **Clear** actions, and cross-tool pivot buttons (`IP`, `Ping`, `DNS`, `Graph ASxxxx`). Use
**Open network utilities** to switch to the `/network-utilities` workspace.

| Category | Tool | Mechanism & Capabilities |
|---|---|---|
| **Connectivity** | **Ping** | Bounded ICMP echo (1–20 packets), RTT bar, loss %, min/avg/max, jitter, reply/failure filter. |
| **Connectivity** | **Traceroute** | ICMP TTL-incrementing path trace (up to 30 hops) with IP lookup pivots. |
| **Connectivity** | **Pathping** | Multi-probe per-hop statistics (4 probes/hop) showing loss % bar, min/avg/max/last RTT, and jitter. |
| **Connectivity** | **Path diagnostics** | Queued **MTR** (with path hash, ASN, probable rate-limit detection), **PMTUD** (DF MTU discovery), and **TCP timing** (SYN-to-SYN-ACK) against saved **Targets**. |
| **DNS & Mail** | **DNS lookup** | Wire-format UDP/TCP client supporting `ALL`, `A`, `AAAA`, `MX`, `NS`, `TXT`, `CNAME`, `SOA`, `PTR`, `SRV`, `CAA`; resolver presets (Configured, System, Cloudflare, Google, Quad9, Custom); secondary fallback; type/text filters. |
| **DNS & Mail** | **MX lookup** | Direct MX query with full-packet compression pointer resolution, UDP/TCP fallback, TTL cache, and primary → secondary resolver fallback. |
| **DNS & Mail** | **NSLookup** | Fast IPv4 system resolver lookup with IP and Ping pivots. |
| **Address & Routing** | **IP lookup** | Local scope classification (private/loopback/link-local never leave the machine), concurrent **IPinfo.io** Lite & Free JSON, **RDAP / port-43 WHOIS**, and offline **GeoIP**. |
| **Address & Routing** | **What is my IP** | Discover this PulseMonitor server's public IPv4 and IPv6 egress addresses. |
| **Address & Routing** | **Domain Whois** | IANA `dns.json` RDAP bootstrap with bounded port-43 WHOIS fallback; masked registrant fields are labelled explicitly. |
| **Address & Routing** | **BGP information** | **ASN Info** & **Whois** (RDAP); **Prefix v4/v6** & **Peer v4/v6** (RouteViews JSON + RIPEstat `asn-neighbours` fallback + batched `as-names` descriptions); **Graph v4/v6** interactive SVG adjacency graph (Upstreams, Target, Peers, Downstreams, hover tooltip with ASN + description, role filters, zoom, and `bgp.he.net` link). |
| **Address & Routing** | **MAC vendor** | Offline IEEE OUI (`MA-L` / `MA-M` / `MA-S`) lookup from the bundled `oui.tsv` registry. |
| **Time & Security** | **SNTP time check** | Strictly read-only SNTPv4 client. Queries 10 curated NTP pool organizations (`pool.ntp.org`, Google, Cloudflare, Apple, Microsoft, NIST, Meta, Ubuntu, Debian, AWS) in parallel or your configured server, showing `Server`, `Endpoint IP`, `Network Time`, `Local Start Time`, `Local End Time`, `Round Trip Delay`, `Offset`, and `Stratum` (`Fastest` badge). |
| **Time & Security** | **Port scanner** | Bounded TCP connect scan (up to 100 ports; presets `common`, `web`, `mail`, or custom list) with Open/Closed/Filtered KPIs and filters. Local networks allowed by default; public targets require explicit opt-in. |
| **Time & Security** | **IP blacklist** | Check a public IPv4 address against supported DNS blocklists. |

> **Air-gapped default:** External lookups (`DNS`, `MX`, `SNTP pools`, `IPinfo`, `RDAP`, `BGP`, and `remote Port Scan`) are disabled by default. Enable them in **Settings → Lookup tools**.

## Settings (`/settings`)

Organized into tabbed sections (**All settings**, **Monitoring**, **Lookup tools**, **Service & security**):
- **Monitoring & Thresholds:** Timing presets (`Fast`, `Balanced`, `Low-noise`), probe interval/retry/timeout/failure threshold, warning thresholds, and live **Estimated time to Down** preview.
- **Notification delivery:** Configure one destination for each of `email`, `chat`, `page`, and `recovery` routes. Supported providers are SMTP, Telegram, Microsoft Teams, Slack, generic webhook, and SMS gateway webhook. Enter provider settings as a JSON object (for example, SMTP requires `host`, `sender`, and `recipient`; Telegram requires `bot_token` and `chat_id`; webhooks require `url`). Credentials are encrypted on the server and are not returned to the UI. Use **Test** to verify a saved destination. Optional quiet hours use an IANA time-zone name; critical notifications bypass quiet hours. The status panel shows queued/failed counts and the latest successful send.
- **Lookup Tools:** Master external lookup switch, RDAP/Domain Whois toggle, Remote port scan toggle, **SNTP time server**, **MX DNS resolver (Primary)**, **MX DNS resolver (Secondary)**, and DPAPI-encrypted **IPinfo.io API token**.
- **Service & Security:** Start/stop the background monitoring engine and change the administrator password (signs out all sessions).

## Where the data lives

| What | Where |
|---|---|
| Program | `%ProgramFiles%\PulseMonitor` |
| Database, settings, encrypted credentials, TLS certs | `%ProgramData%\PulseMonitor` |
| Logs (rotating, 10 MB × 5) | `%ProgramData%\PulseMonitor\logs` |
| Pre-upgrade database dumps | `%ProgramData%\PulseMonitor\backup` |

PostgreSQL listens only on `127.0.0.1`.

## Back up, restore, and password reset

Upgrades automatically dump the database before replacing files. To take a manual backup from an elevated PowerShell:

```powershell
& "$env:ProgramFiles\PulseMonitor\PulseMonitor\PulseMonitor.exe" `
  --backup-database `
  --pg-dump "$env:ProgramFiles\PulseMonitor\PostgreSQL\bin\pg_dump.exe" `
  --output "D:\backups\pingmonitor.dump"
```

To reset the administrator password from an elevated PowerShell:

```powershell
& "$env:ProgramFiles\PulseMonitor\PulseMonitor\PulseMonitor.exe" `
  --set-admin-password `
  --password-file C:\temp\new-password.txt
```

## Troubleshooting

1. **Check Windows services:** `Get-Service PulseMonitor, PulseMonitorDatabase`
2. **Check health probe:** `Invoke-RestMethod https://127.0.0.1:59698/healthz` (use `-SkipCertificateCheck` in PowerShell 7 for the self-signed cert).
3. **Read service logs:** `Get-Content "$env:ProgramData\PulseMonitor\logs\service.log" -Tail 40`
4. **Uninstall:** Run **Uninstall PulseMonitor** from the Start menu; choose **Yes** to keep history/settings or **No** to remove all data.
