# PulseMonitor 1.9.4

Adds **IPinfo.io Lite + Free JSON** geolocation and ASN enrichment to **IP Lookup** with DPAPI-encrypted token configuration in Settings (`ADR-051`).

## What changed

- **IPinfo.io Lite & Free JSON integration (`ADR-051`):**
  - `IpLookupRunner` now queries `https://ipinfo.io/{ip}/json` (city, region, postal, coordinates, timezone, hostname, anycast, org/ASN) and, when a token is configured, `https://api.ipinfo.io/lite/{ip}` (unlimited ASN, organisation, `as_domain`, country, and continent) alongside RDAP and offline GeoIP.
  - Private, loopback, link-local, and reserved addresses continue to be classified locally and never leave the machine.
- **Encrypted API token management (`/settings` & DPAPI):**
  - Added an **IPinfo.io API token** input with show/hide toggle, `Token configured` badge, and **Remove saved token** action under **Settings → Lookup tools** (or via `PINGMONITOR_IPINFO_TOKEN`).
  - Tokens are encrypted with machine-scope Windows DPAPI in `%ProgramData%\PulseMonitor\config\ipinfo.json` and never echoed back over `GET /api/settings` or written to audit logs.
- **IP Lookup results table (`ToolResults.tsx`):**
  - Displays `Hostname`, `Location` (`city, region, country (code), postal`), `Continent`, `Coordinates`, `Timezone`, `ASN` (`ASN (as_domain)`), `Organisation / ISP`, and `Anycast`.
- Includes all `1.9.3` firewall profile fixes (`ADR-050`), `1.9.2` organized Settings UI, `1.9.1` installer HTTPS readiness fixes, and `1.9.0` default HTTPS (`ADR-048`) + topbar service toggle (`ADR-049`).

## Verification

- Backend: `522` unit/API tests pass (`112` PostgreSQL integration tests skipped without a local DB, `3` live-network tests deselected), `ruff` and `mypy` clean on `app/`.
- Frontend: `21` test files / `78` tests pass (`vitest`), `eslint`, `tsc --noEmit`, `prettier` (on updated files), and `vite build` pass.
- Packaged version is `1.9.4`.
