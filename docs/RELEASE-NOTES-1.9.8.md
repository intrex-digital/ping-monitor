# PulseMonitor 1.9.8

Fixes the **BGP Information** Peers view, batched ASN description enrichment, and graph hover tooltip positioning.

## What changed

- **BGP Peers Fallback (`bgp.py`):**
  - When RouteViews `/rib/peers` returns an empty list, `query_routeviews` automatically falls back to RIPEstat `asn-neighbours` filtered by IPv4/IPv6 peer counts and enriched with ASN descriptions.
- **Batched ASN Descriptions (`bgp.py`):**
  - Added batched RIPEstat `as-names` lookups (`20` ASNs per call) with `as-overview` retry fallback so all upstream, peer, and downstream ASNs in `graph4`/`graph6`, `prefix4`/`prefix6`, and `peer4`/`peer6` display descriptions reliably.
- **BGP Graph Single Clamped Tooltip (`BgpGraph.tsx`):**
  - Removed the duplicate native SVG `<title>` tooltip and clamped the styled `role="tooltip"` card inside the graph bounds (`8px` padding) while keeping all SVG edge and node hover highlights intact.

## Verification

- Backend: `pytest tests/test_bgp.py tests/test_lookup_runners.py` (`14/14` passed), `ruff check`, and `mypy app/network/lookup/bgp.py` passed.
- Frontend: `tsc --noEmit`, `eslint .`, `vitest run src/features/tools/ToolResults.test.tsx` (`13/13` passed), and `vite build` passed.
- Packaged version is `1.9.8` (`installer/output/PulseMonitor-Setup.exe`).
