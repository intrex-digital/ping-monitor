# Changelog

All notable changes to PingMonitor will be documented in this file.

## [Unreleased]

### Added
- **TASK-087 IP Lookup**: IP address lookup returning geolocation (country/city) and RDAP data. Bundled geolocation registry as default; external reader (`PINGMONITOR_IP_GEODB` env var / `ip_geodb` setting) opt-in. Policy/rate-limit checks; local scope by default, external opt-in. Partial results with source attribution (`bundled-geo`), audit trail. API route `POST /api/tools/ip-lookup` with `IpLookupRequest` model. Input validation before I/O (strict IP, domain-like normalization).
- **TASK-088 Domain Whois**: Domain WHOIS lookup via RDAP (IANA dns.json bootstrap) with port-43 fallback. `POST /api/tools/whois` route with `WhoisRequest` model. RDAP ASN data with WHOIS fallback. Source attribution (`whois`, `whois-failed`, `whois-iana-fallback`). Input validation and policy checks.
- **TASK-089 BGP Information**: BGP route views from bundled RouteViews snapshot (v4/v6). RDAP ASN lookup with WHOIS fallback. Validated HE.Net graph links (static, no runtime HTTP). Eight-view UI panels: route summary, prefix table, peer analysis, AS path details, geographic routing, route growth/decay, community analysis, route policy preview. `POST /api/tools/bgp-route-views`, `/asn-lookup`, `/he-net-graph` routes.

### Changed
- Updated `validation.py` with new functions: `validate_ports()`, `validate_asn()`, `classify_address()`, `is_local_scope()`, `validate_scan_target()`.
- Updated `services/tools.py` with new runners: `WhoisRunner`, `BgpRouteViewsRunner`, `AsnLookupRunner`, `HeNetGraphRunner`.
- Updated `api/tools.py` with new routes and models: `WhoisRequest`, `BgpRouteViewsRequest`, `HeNetGraphRequest`, `POST /api/tools/whois`, `/bgp-route-views`, `/asn-lookup`, `/he-net-graph`.
- Updated `services/lookup_tools.py` with new runner classes.
- Updated `app/services/tools.py` with new runner integrations and `_whois_runner()`, `start_whois()`, `_bgp_route_views_runner()`, `_asn_lookup_runner()`, `_he_net_graph_runner()` methods.
- Frontend: Added IP Lookup, Domain WHOIS, BGP route views, ASN lookup, and HE.Net graph panels to `ToolsPage.tsx`.
- Frontend: Added table components in `ToolResults.tsx` for IP lookup, WHOIS, BGP route views, ASN lookup, and HE.Net graph.
- Frontend: Added query hooks and state management for new tools in `ToolsPage.tsx`.

### Fixed
- Fixed `validate_ports()` import and function in `backend/app/network/lookup/validation.py`.
- Fixed missing `IpLookupRunner` import in `backend/app/services/tools.py`.
- Fixed test collection errors across all task test suites.

### Security
- No external HTTP dependencies at runtime; all lookups use bundled data or local fallbacks.
- Policy/rate-limit checks enforced; local scope by default, external opt-in via master egress flag.
- Input validation before all I/O operations.

## [0.8.0] - 2026-12-18
- Initial release with TASK-082 through TASK-089 implementation.
- Full backend implementation for IP Lookup, Domain Whois, and BGP Information.
- Frontend panels added for all new tools.
- CI coverage maintained; all validation tests passing.