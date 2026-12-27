# QA Report — 1.8.0

**Date:** 18 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 79,243,216 bytes
**SHA-256:** `F9B8C68AABF2D29F46E767B3230D8B6F3EAD6168DB148F7471B3326A9DB025C7`
**Packaged version:** `1.8.0`

## Checks

| Check | Result |
|---|---|
| Egress default off (`PINGMONITOR_EXTERNAL_LOOKUPS=0`) & explicit `422` reasons | pass |
| `GET /api/tools/status` session protection, tool states & attribution | pass |
| MAC Lookup (MA-L/MA-M/MA-S longest prefix, locally administered) | pass |
| MX Lookup (UDP + TCP fallback, ID/question check, TTL cache) | pass |
| SNTP Lookup (RFC offset/delay, read-only assertion) | pass |
| Port Scanner (open/closed/filtered, <=100 ports, local-only default) | pass |
| IP Lookup (local scope guard, RDAP + port-43 fallback, GeoIP reader, partial results) | pass |
| Domain Whois (IANA `dns.json` bootstrap, port-43 fallback, redacted labelling) | pass |
| BGP Information (RouteViews `af=4\|6` + single 429 retry, RDAP ASN, HE.net links) | pass |
| Backend unit/API tests (`pytest`) | 508 passed (112 integration skipped, 3 live deselected) |
| Backend lint/types (`ruff` + `mypy` on `app/` & lookup test suites) | pass |
| Frontend tests/typecheck/lint/build (`vitest`, `tsc`, `eslint`, `vite build`) | 19 files / 73 tests passed |
| Application package (`build-app.ps1`) & `--version` | `1.8.0` (43.4 MB) |
| Installer build (`ISCC.exe installer/pulsemonitor.iss`) | pass |

## Notes

- PostgreSQL integration tests (`112`) skipped because no local PostgreSQL instance was running during the unit test run; CI runs them against PostgreSQL 17.
- Live-network tests (`3`) deselected (`-m "not live"`).
- Clean Windows VM install/upgrade verification remains manual per `docs/RELEASING.md`. Installer remains unsigned.
