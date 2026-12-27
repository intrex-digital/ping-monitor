# PulseMonitor 1.9.5

Fixes **MX Lookup** DNS compression parsing and **DNS Lookup / SNTP Time Check** runner dispatch, adds **two MX/DNS resolvers** with automatic fallback, **NTP pool organizations** for SNTP, a **multi-record DNS Lookup** tool, an **interactive BGP propagation graph**, and a **dynamic tool switcher** on `/tools`.

## What changed

- **MX Lookup & Dual DNS Resolvers (`dns_rr.py`, `SettingsPage.tsx`):**
  - Fixed `parse_mx_response` to pass the full DNS packet buffer to `parse_name` so compression pointers inside RDATA (used by Cloudflare `1.1.1.1` and others) resolve cleanly instead of reporting `"DNS reply has a looping compression pointer"`.
  - Added **MX DNS resolver (Primary)** and **MX DNS resolver (Secondary)** (`dns_resolver_secondary` / `PINGMONITOR_DNS_RESOLVER_SECONDARY`) with automatic fallback on timeout or transport/parse failure.
- **DNS Lookup Tool (`POST /api/tools/dns-lookup`):**
  - Supports `ALL`, `A`, `AAAA`, `MX`, `NS`, `TXT`, `CNAME`, `SOA`, `PTR`, `SRV`, and `CAA` records, resolver presets (Configured, System, Cloudflare, Google, Quad9, Custom), and interactive record-type filters.
- **SNTP Pool Organizations (`POST /api/tools/sntp-lookup`):**
  - Added 10 curated NTP pool organizations (`pool.ntp.org`, Google, Cloudflare, Apple, Microsoft, NIST, Meta, Ubuntu, Debian, AWS) alongside the configured single-server mode, displaying `Server`, `Endpoint IP`, `Network Time`, `Local Start Time`, `Local End Time`, `Round Trip Delay`, `Offset`, and `Status`.
- **Interactive BGP Propagation Graph (`BgpGraph.tsx`, `bgp.py`):**
  - `Graph v4` and `Graph v6` now render an interactive SVG adjacency graph (Upstreams, Target ASN, Peers, Downstreams) from RIPEstat JSON (with RouteViews fallback and `bgp.he.net` link-out), role filters, zoom controls, and one-click ASN pivoting.
- **Dynamic Tools Switcher & Results (`ToolsPage.tsx`, `ToolResults.tsx`):**
  - Replaced the stacked layout with a grouped sidebar/tab switcher, live tool filter, recent runs strip, KPI summary cards, inline RTT/loss bars, Copy JSON / Export CSV actions, and cross-tool pivots.
  - Fixed `ToolService._start` argument ordering for `DnsLookupRunner.run` and `SntpLookupRunner.run` so neither raises `"The tool stopped unexpectedly"`.

## Verification

- Backend: `pytest` (`80/80` passed across lookup, DNS, MX, SNTP, BGP, settings validation, and tool runner suites), `ruff check`, and `mypy` passed.
- Frontend: `tsc --noEmit`, `eslint .`, `vitest run` (`ToolResults.test.tsx` `12/12` passed), and `vite build` passed.
- Packaged version is `1.9.5` (`installer/output/PulseMonitor-Setup.exe`).
