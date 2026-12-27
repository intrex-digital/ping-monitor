# PulseMonitor 1.8.0

Network lookup tools: MAC Lookup, MX Lookup, SNTP Lookup, Port Scanner, IP Lookup, Domain Whois and BGP Information.

## What changed

- **Lookup policy & egress safety (`PINGMONITOR_EXTERNAL_LOOKUPS=0` default):**
  - Outbound lookups remain off by default so air-gapped installations keep working with zero unexpected internet traffic.
  - Added `GET /api/tools/status` so the Tools UI displays explicit **Enabled** / **Disabled** states, reasons why a disabled tool cannot run, privacy notices and data attribution.
  - Strict input validation before any I/O (`422` for invalid/oversized inputs or disabled flags) and per-tool rate limiting plus the shared 4-run concurrency cap (`429` with `Retry-After: 5`).
- **Offline-capable & local-network tools:**
  - **MAC Lookup (`POST /api/tools/mac-lookup`):** Bundled IEEE OUI/MA-M/MA-S registry (`54,817` prefixes) with longest-prefix matching and locally administered MAC detection.
  - **MX Lookup (`POST /api/tools/mx-lookup`):** Minimal in-process DNS MX client over UDP with TCP fallback on truncation, ID/question validation, 20-record cap and TTL cache.
  - **SNTP Lookup (`POST /api/tools/sntp-lookup`):** Read-only one-shot SNTPv4 client reporting offset, delay and stratum without ever modifying the system clock.
  - **Port Scanner (`POST /api/tools/port-scan`):** Bounded TCP-connect scan (up to 100 ports, `common`/`web`/`mail` presets), restricted to loopback/RFC1918/link-local targets unless `PINGMONITOR_PORT_SCAN_REMOTE=1`.
- **Opt-in external & composite lookup tools:**
  - **IP Lookup (`POST /api/tools/ip-lookup`):** Local scope classification (private/loopback/link-local/reserved addresses never leave the machine), IANA RDAP bootstrap with bounded port-43 fallback, optional offline DB-IP geolocation reader (`PINGMONITOR_GEOIP_DB`), and partial-result source status reporting.
  - **Domain Whois (`POST /api/tools/domain-whois`):** RDAP via IANA `dns.json` bootstrap with bounded port-43 fallback and explicit `redacted` labelling for masked registrant fields.
  - **BGP Information (`POST /api/tools/bgp-info`):** Eight views — `info` and `whois` from RDAP/WHOIS, `prefix4`/`prefix6` and `peer4`/`peer6` from RouteViews JSON (`af=4|6` with a single bounded 429 retry), and `graph4`/`graph6` as validated external `bgp.he.net` links (no HTML scraping).
- **Tools UI:**
  - Structured result tables for every new tool, BGP eight-view selector, search/filter support, and safe external link rendering for HE.net propagation graphs.

## Verification

- Backend: `508` unit/API tests pass (`112` PostgreSQL integration tests skipped without a local DB, `3` live-network tests deselected), `ruff check` and `mypy` clean on `app/` and new lookup test suites.
- Frontend: `19` test files / `73` tests pass (`vitest`), `eslint`, `tsc --noEmit`, `prettier` (on updated files) and `vite build` pass.
- Packaged version is `1.8.0`.

## Attribution

- IEEE Standards Association OUI / MA-M / MA-S registries.
- IP Geolocation by DB-IP (<https://db-ip.com>, CC BY 4.0) when an offline GeoIP dataset is configured.
- IANA RDAP bootstrap registries and RouteViews API.
