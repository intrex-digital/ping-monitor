# PulseMonitor 1.9.6

Improves the **BGP Information** tool with ASN descriptions in the **Prefixes**, **Peers**, and **Graph Neighbours** tables and an interactive hover tooltip in the **BGP Propagation Graph**.

## What changed

- **BGP Prefixes & Peers Descriptions (`bgp.py`, `ToolResults.tsx`):**
  - Added ASN description extraction from RouteViews fields and cached parallel enrichment via RIPEstat `as-overview` for `prefix4`, `prefix6`, `peer4`, `peer6`, `graph4`, and `graph6`.
  - Added the **Description** column to the **Prefixes**, **Peers**, and **Graph Neighbours** tables.
- **BGP Graph Hover Tooltip (`BgpGraph.tsx`):**
  - Hovering or focusing any ASN node in the SVG graph highlights connected edges and displays a tooltip with the **ASN**, **Role** badge, **Description**, and peer count.

## Verification

- Backend: `pytest tests/test_bgp.py tests/test_lookup_runners.py` (`13/13` passed), `ruff check`, and `mypy app/network/lookup/bgp.py` passed.
- Frontend: `tsc --noEmit`, `eslint .`, `vitest run src/features/tools/ToolResults.test.tsx` (`13/13` passed), and `vite build` passed.
- Packaged version is `1.9.6` (`installer/output/PulseMonitor-Setup.exe`).
