# Changelog

All notable changes to PingMonitor will be documented in this file.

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
