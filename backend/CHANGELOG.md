# Changelog

All notable changes to PulseMonitor will be documented in this file.

## [2.0.13] - 2026-12-30

### Added
- Show the latest probe latency beside each device's status in site diagram and tree views.
- Include public-safe target latency in the public site hierarchy.

### Improved
- Replace text labels in the site view switcher with accessible diagram and tree icons.
- Focus Public Status on the selected site hierarchy instead of the legacy hosts table.

## [2.0.12] - 2026-12-30

### Added
- Add a dedicated Network Utilities page for IPAM, subnet discovery, Wake-on-LAN, and mail health.
- Add site diagram and tree views to Groups & sites and Public Status, including device states.
- Expose public-safe site, group, and target status data without target addresses.

### Improved
- Keep Groups & sites focused on site and group management with consistent site selection.

## [2.0.11] - 2026-12-30

### Added
- Add group and site management workflows for assigning targets to groups and groups to sites.
- Add a site hierarchy diagram showing group membership and current monitored device status.

### Improved
- Make group and site editing and membership management available directly from the inventory page.
- Store the one-site-per-group relationship in the database and enforce site-scoped access.

## [2.0.10] - 2026-12-30

### Fixed
- Enforce site-based access for operators and viewers across linked resources and live status.
- Restrict tool-run snapshots and live output to the user who started each run.
- Surface failed data loads with retry controls across application modules.
- Normalize PostgreSQL CIDR results before IPAM prefix serialization to prevent managed-prefix
  listing failures.

### Improved
- Complete user update/delete and TOTP management workflows.
- Connect target diagnostics and inventory/IPAM workflows; refresh the architecture and module audit.
- Upgrade AsyncSSH to 2.25.0 to address upstream SSH protocol vulnerabilities.

## [2.0.9] - 2026-12-29

### Added
- Add context-aware links between monitoring hosts, targets, IPAM records, and network tools.
- Prefill tool targets and ports from URL parameters so diagnostics start with the selected asset.
- Add pivots from ping and path diagnostics results to IP lookup.

### Improved
- Connect IPAM address search and address records to IP lookup and ping workflows.

## [2.0.8] - 2026-12-29

### Added
- **ISP IP address management**: Track APNIC/upstream source blocks, customer accounts, prefix
  assignments, gateway links, reservations, and allocation history in one manager workspace.
- **Prefix operations**: Allocate, split, merge, resize, and summarize IPv4/IPv6 ranges with
  hierarchy and recorded-address safeguards.
- **Staged IPAM imports and reports**: Validate bounded CSV/TSV/XLS/XLSX/ODS imports before commit,
  support guarded undo, search addresses, and export block/customer/provider reports.
- Added detailed operator and architecture documentation with workflow screenshots.

### Improved
- Preserve released prefix/address history, apply configurable quarantine, and include explicit host
  records in block utilization without double-counting assigned or reserved prefixes.
- Keep IANA special-purpose data reference-only; record actual upstream provenance separately.

## [2.0.7] - 2026-12-29

### Added
- **ISP IPAM lease tracking**: Record customer ownership and lease dates on managed prefixes,
  allocated subnets, and individual address assignments.
- **Lease and utilization monitoring**: Configure expiry and capacity thresholds and review
  authenticated in-app warnings for prefixes and address records.
- **Durable IPAM history**: Preserve actor-attributed before/after snapshots for prefix, subnet,
  address, and monitoring-setting changes.

### Improved
- Treat IANA special-purpose ranges strictly as reference data rather than managed allocations.
- Extend the IPAM guide with ISP allocation, monitoring, and audit workflows.

## [2.0.6] - 2026-12-29

### Added
- **IP Address Management**: Add VRF-scoped IPv4/IPv6 prefix inventory, parent-child hierarchy,
  first-free subnet allocation, paginated address tables, detailed address records, CSV export, and
  explicit synchronization of IANA's IPv4 and IPv6 special-purpose registries.
- Added the dedicated IPAM workspace to Manage navigation and documented prefix, address, and IANA
  workflows in the operator guide.

### Fixed
- Preserve child prefixes and recorded addresses when editing a managed prefix; reject edits that
  would exclude them. Serialize prefix and address changes to avoid races with subnet allocation.

## [2.0.5] - 2026-12-28

### Fixed
- **Authentication**: Ask for an OTP only after the username and password are accepted, decrypt
  protected TOTP secrets before verification, and allow directory users to sign in after their
  account has been provisioned.
- **Initial administrator setup**: Collect the username and password during a fresh installation,
  preserve the administrator username during upgrades, and protect the first administrator from
  deletion regardless of its name.

### Improved
- Updated the English and Bangla setup documentation with screenshots of the credentials and
  conditional two-factor screens.

## [2.0.4] - 2026-12-28

### Added
- **What is my IP**: Reports the PulseMonitor server's public IPv4 and IPv6 egress addresses.
- **IP blacklist**: Checks public IP addresses against supported DNS blocklists and reports
  provider-specific outcomes.
- Added detailed English and Bangla documentation with example screenshots for both tools.

## [2.0.3] - 2026-12-28

### Improved
- **Navigation**: Grouped signed-in destinations into responsive, keyboard-accessible menus with
  active-route highlighting and outside-click/Escape dismissal.

## [2.0.2] - 2026-12-27

### Fixed
- **Windows upgrades and port detection**: The installer treats a port with no listener as available,
  accepts the port already owned by the existing PulseMonitor/PingMonitor process, and continues to
  reject unrelated listeners.
- **Database migrations 0008 and 0011**: Preserve the preformatted notification-outbox constraint
  name, and avoid PostgreSQL's reserved `window` keyword as an update alias.

## [2.0.1] - 2026-12-27

### Fixed
- **Windows upgrade from PingMonitor 1.9.x**: Stop the legacy services before replacing PostgreSQL
  files, back up through the previous executable, migrate its database/configuration to the
  PulseMonitor data directory, and remove the old service registrations. Installer service commands
  now use the selected install directory, including upgrades that retain the old folder name.

## [2.0.0] - 2026-12-27

### Added
- PulseMonitor 2.0 completes the platform roadmap with enterprise users and roles, LDAP/AD
  authentication, TOTP, remote probes and topology, API tokens, Prometheus metrics, IPv6 probe
  support, configuration backup and server agents.
- Release hardening includes verified update installer SHA-256/size checks, optional public status,
  encrypted database backups, restore confirmation and bounded log rotation.

## [1.9.13] - 2026-12-20

### Fixed
- **TargetProbeRunner Startup (`target_runner.py`)**: Fixed `LocalProbeWorker` task launch/shutdown to use `LocalProbeWorker.run(stop_event)` instead of nonexistent `start()`/`stop()` methods, resolving the `AttributeError` during service startup.

## [1.9.12] - 2026-12-20

### Added
- **Live v2 Targets Probing (`target_runner.py`, `main.py`, `targets.py`)**: Wired `TargetProbeRunner` (`LocalProbeWorker`, `ProbeScheduler`, `IngestionWriter`, `RollupBuilder`, and `AlertEvaluator`) into application startup, Target CRUD reload hooks, and monitoring start/stop controls so enabled Targets automatically probe and populate live RTT, packet loss, 1m/1h latency rollups, incidents, and raw samples.

## [1.9.11] - 2026-12-20

### Added
- **In-App GitHub Update Check & Auto-Update (`updates.py`, `SettingsPage.tsx`)**: Added an **Application Updates** card in **Settings → Service & security** to check GitHub releases (`GET /api/system/update`), pull & rebuild from GitHub in source mode or download/stage `PulseMonitor-Setup.exe` in packaged Windows service mode (`POST /api/system/update/apply`, `GET /api/system/update/installer`).

## [1.9.10] - 2026-12-20

### Added
- **Multi-Select Console Device Picker in `+ Add Target` (`TargetFormDialog.tsx`)**: Upgraded **Pick from Console device list (optional)** to a searchable multi-select checkbox dropdown with **Select all**, **Clear**, and `already in Targets` badges so multiple Console devices can be added to Targets in one submission (`Add N targets`) while inheriting each device's group as `site`.

## [1.9.9] - 2026-12-20

### Added
- **Multi-Device `+ Add Host` (`HostFormDialog.tsx`)**: Added an **Add more** button to queue multiple device entries in a single submission (`Add N hosts`), with per-entry **Remove** controls.
- **Console Device Picker in `+ Add Target` (`TargetFormDialog.tsx`)**: Added **Pick from Console device list (optional)** to auto-fill `Description`, `Host or IP`, and `Site` from existing Console hosts.

### Improved
- **Documentation & README (`content.ts`, `USER-GUIDE.md`, `README.md`)**: Updated the bilingual in-app `/docs` manual (`EN`/`BN`), `docs/USER-GUIDE.md`, and `README.md` to cover all 13 network & lookup tools, HTTPS default, top-bar service toggle, Console/Targets workflows, and Settings.

## [1.9.8] - 2026-12-19

### Fixed
- **BGP Peers Fallback (`bgp.py`)**: Added automatic RIPEstat `asn-neighbours` fallback when RouteViews `/rib/peers` returns an empty list, filtered by IPv4/IPv6 peer counts and enriched with ASN descriptions.
- **Batched BGP ASN Descriptions (`bgp.py`)**: Switched multi-ASN description enrichment to batched RIPEstat `as-names` requests with `as-overview` retry fallback so all upstreams, peers, and downstream ASNs consistently display descriptions.
- **BGP Graph Single Clamped Tooltip (`BgpGraph.tsx`)**: Removed the duplicate native SVG `<title>` tooltip and anchored the app's `role="tooltip"` card inside the graph container bounds so it never clips or overrides the border.

## [1.9.7] - 2026-12-19

### Fixed
- **BGP Graph Single Hover Tooltip (`BgpGraph.tsx`)**: Removed the duplicate browser-native SVG `<title>` tooltip so hovering an ASN node displays only our app's custom tooltip with ASN, role, description, and peer count while preserving all SVG edge and node highlights.

## [1.9.6] - 2026-12-19

### Improved
- **BGP Prefixes & Peers Descriptions (`bgp.py`, `ToolResults.tsx`)**: Added ASN description extraction and cached RIPEstat `as-overview` enrichment for **Prefixes** (`prefix4`/`prefix6`), **Peers** (`peer4`/`peer6`), and **Graph Neighbours** (`graph4`/`graph6`) tables, displaying a dedicated **Description** column.
- **BGP Graph Hover Tooltip (`BgpGraph.tsx`)**: Hovering or focusing any ASN node in the BGP propagation graph now highlights connected edges and displays a tooltip with the **ASN**, **Role**, **Description**, and peer count.

## [1.9.5] - 2026-12-19

### Added
- **DNS Lookup Tool**: Added multi-record DNS lookup (`A`, `AAAA`, `MX`, `NS`, `TXT`, `CNAME`, `SOA`, `PTR`, `SRV`, `CAA`, and `ALL`) with resolver presets, custom DNS server override, record type filter pills, and secondary resolver fallback (`app/network/lookup/dns_rr.py`, `DnsLookupRunner`, `POST /api/tools/dns-lookup`).
- **SNTP Pool Organizations**: Added 10 curated NTP pool organizations (`pool.ntp.org`, `google`, `cloudflare`, `apple`, `microsoft`, `nist`, `meta`, `ubuntu`, `debian`, `aws`) querying all pool endpoints in parallel and reporting `Server`, `Endpoint IP`, `Network Time`, `Local Start Time`, `Local End Time`, `Round Trip Delay`, `Offset`, and `Stratum`.
- **Interactive BGP Propagation Graph**: Added full IPv4/IPv6 adjacency graph rendering (`BgpGraph.tsx`) backed by RIPEstat `asn-neighbours` and `as-overview` JSON APIs (with RouteViews fallback and `bgp.he.net` link-out), role filters (`All`, `Upstreams`, `Peers`, `Downstreams`), zoom controls, and one-click ASN pivoting.
- **Secondary MX/DNS Resolver**: Added `dns_resolver_secondary` (`PINGMONITOR_DNS_RESOLVER_SECONDARY`) across Settings, API, and lookup runners for automatic fallback.
- **Dynamic Tools Switcher & Workspace**: Reorganized `/tools` into a grouped tool switcher with live filtering, recent runs strip, quick-start examples, KPI summary cards, inline RTT/loss bars, Copy JSON / Export CSV actions, and cross-tool pivoting.

### Fixed
- **MX Lookup Compression Pointer Error**: Fixed `parse_mx_response` slicing `rdata` before calling `parse_name`, which caused Cloudflare and other resolvers compressing MX exchange suffixes back into the packet header/question to fail with `"DNS reply has a looping compression pointer"`.
- **DNS Lookup & SNTP Runner Dispatch**: Fixed `ToolService._start` argument order for `DnsLookupRunner.run` and `SntpLookupRunner.run` so `emit` is always passed as the final positional argument instead of raising `TypeError` (`"The tool stopped unexpectedly"`).
- **Logs Page Route**: Restored `LogsPage.tsx` under `frontend/src/features/history/LogsPage.tsx` and updated `App.tsx`.

## [1.9.4] - 2026-12-18

### Added
- **IPinfo.io Lite + Free JSON Geolocation & ASN (`ADR-051`)**: Enriched **IP Lookup** (`app/network/lookup/ipinfo.py`, `IpLookupRunner`) with concurrent calls to `https://ipinfo.io/{ip}/json` (city, region, postal, coordinates, timezone, hostname, anycast, org/ASN) and `https://api.ipinfo.io/lite/{ip}` (ASN, AS domain, organisation, full country name/code, continent) when a token is configured.
- **DPAPI Token Storage & Settings UI**: Added machine-scope Windows DPAPI token persistence (`%ProgramData%\PulseMonitor\config\ipinfo.json` or `PINGMONITOR_IPINFO_TOKEN`), `ipinfo_configured` / `ipinfo_token` in `/api/settings`, an **IPinfo.io API token** input with show/hide & remove controls under **Settings → Lookup tools**, and expanded IP Lookup result rows (`ToolResults.tsx`).

## [1.9.3] - 2026-12-18

### Fixed
- **Windows Firewall Network Access (`ADR-050`)**: Changed the inbound `PulseMonitor` firewall rule added by `installer/scripts/install-service.ps1` from `profile=domain,private` to `profile=any` (`Domain`, `Private`, `Public`) when configured with a non-loopback address so same-network devices can reach the dashboard even on Windows networks defaulting to the `Public` profile. Loopback-only (`127.0.0.1`) installs still keep the port closed.

## [1.9.2] - 2026-12-18

### Improved
- **Organized & Interactive Settings Page (`SettingsPage.tsx`)**: Reorganized `/settings` into tabbed sections (`All settings`, `Monitoring`, `Lookup tools`, `Service & security`), added dirty-state tracking and **Discard changes**, one-click timing presets (`Fast`, `Balanced`, `Low-noise`) with a live **Estimated time to Down** preview, air-gapped vs. external diagnostics quick actions, accessible `role="switch"` toggles with a master-switch warning banner, a live **Monitoring Service** start/stop card synced with the top bar, and password visibility toggle, length counter, and confirmation check.

## [1.9.1] - 2026-12-18

### Fixed
- **Installer HTTPS `/healthz` Probe**: Replaced the PowerShell `{ $true }` scriptblock delegate in `Wait-DashboardReady` (`installer/scripts/install-service.ps1`) with a compiled C# `PulseMonitorTlsBypass` callback and `HttpWebRequest` so .NET IO-thread TLS certificate validation never fails with `There is no Runspace available to run scripts in this thread` during installation or upgrade.
- **Installer Service Rollback & Error Reporting**: Stopped `PulseMonitor` cleanly before uninstalling on failed setup (`install-service.ps1`), and updated `installer/pulsemonitor.iss` to fall back to `install-service.ps1.output.log` when `PulseMonitorService.err.log` is unavailable or locked.

## [1.9.0] - 2026-12-18

### Added
- **Topbar Service Toggle (ADR-049)**: Replaced the static `Live`/`Offline` badge in `AdminTopBar` (`TopBar.tsx`) with an interactive toggle button (`Live` / `Service Off` / `Starting` / `Offline`) backed by `GET /api/monitoring/status`, `POST /api/monitoring/start`, and `POST /api/monitoring/stop` (`app/api/monitoring.py`, `EngineRunner.stop(dispose_db=False)`). Stopping monitoring pauses background pinging while keeping the dashboard, Live WebSocket, and on-demand lookup tools responsive, and records `monitoring.started` / `monitoring.stopped` audit events.
- **HTTPS by Default (ADR-048)**: PulseMonitor now serves HTTPS out of the box (`PINGMONITOR_TLS=1` default). On startup or setup (`--ensure-tls-cert`), `app/core/tls.py` automatically generates and reuses a 2048-bit RSA self-signed certificate (`cert.pem`, `key.pem`) in `%ProgramData%\PulseMonitor\certs` using built-in Windows `.NET` cryptography, or loads operator-supplied PEM files via `PINGMONITOR_SSL_CERTFILE` / `PINGMONITOR_SSL_KEYFILE`. Added `Strict-Transport-Security`, `Secure` session cookies over HTTPS, HTTPS health-check probes and shortcuts in the installer, and self-signed TLS support in `scripts/qa_smoke.py`.

## [1.8.1] - 2026-12-18

### Added
- **Lookup Settings UI & Persistence**: Added `external_lookups`, `rdap_lookups`, `port_scan_remote`, `sntp_server`, and `dns_resolver` to `GET`/`PUT /api/settings`, `SettingsService`, `ToolService.apply_lookup_settings()`, and the **Settings** page (`SettingsPage.tsx`) so operators can enable external lookups and configure SNTP/DNS servers directly from the dashboard while preserving air-gapped defaults (`false`).
- **Tools Page Shortcut**: Added an **Enable in Settings** link in `ToolsPage.tsx` when external lookups are disabled.

## [1.8.0] - 2026-12-18

### Added
- **Lookup infrastructure (TASK-082)**: Egress policy flags in `app/core/config.py` (`PINGMONITOR_EXTERNAL_LOOKUPS=0` default), strict input validators and local-scope classifier (`app/network/lookup/validation.py`), bounded HTTP/port-43/UDP clients (`app/network/lookup/client.py`), TTL cache (`app/network/lookup/cache.py`), rate limiter and audit helper (`app/services/lookups.py`).
- **MAC Lookup (TASK-083)**: Build-time IEEE MA-L/MA-M/MA-S registry (`backend/scripts/build_oui_data.py`, `app/data/oui.tsv`), longest-prefix match and locally-administered handling (`app/network/lookup/oui.py`), `POST /api/tools/mac-lookup`.
- **MX Lookup (TASK-084)**: Minimal in-process DNS RR client over UDP with TCP fallback on truncation (`app/network/lookup/dns_rr.py`), TTL cache, `POST /api/tools/mx-lookup`.
- **SNTP Lookup (TASK-085)**: One-shot read-only SNTPv4 client (`app/network/lookup/sntp.py`), `POST /api/tools/sntp-lookup`.
- **Port Scanner (TASK-086)**: Bounded TCP-connect scanner (up to 100 ports, `common`/`web`/`mail` presets, local-network default with `PINGMONITOR_PORT_SCAN_REMOTE=0`), `POST /api/tools/port-scan`.
- **IP Lookup (TASK-087)**: IANA RDAP bootstrap + port-43 fallback (`app/network/lookup/rdap.py`), local classification + optional offline DB-IP geolocation reader (`app/network/lookup/geolocation.py`, `backend/scripts/build_geoip_data.py`), partial-result source statuses and attribution, `POST /api/tools/ip-lookup`.
- **Domain Whois (TASK-088)**: RDAP via IANA `dns.json` bootstrap with bounded port-43 fallback, redacted registrant labelling, `POST /api/tools/domain-whois`.
- **BGP Information (TASK-089)**: RouteViews JSON adapter (`af=4|6` prefixes and peers with single bounded 429 retry), RDAP ASN info and Whois, validated HE.net Graph v4/v6 external links (`app/network/lookup/bgp.py`), `POST /api/tools/bgp-info`.
- **Tools UI & Status (TASK-090)**: `GET /api/tools/status` explicit enabled/disabled state and attribution; Tools page panels, eight-view BGP selector, and structured result tables in `ToolsPage.tsx` and `ToolResults.tsx`.
