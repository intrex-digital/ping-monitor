# PulseMonitor 1.9.7

Removes the duplicate browser-native tooltip when hovering ASN nodes in the **BGP Propagation Graph**.

## What changed

- **BGP Graph Hover Tooltip (`BgpGraph.tsx`):**
  - Removed the native SVG `<title>` element inside ASN node groups so hovering displays only PulseMonitor's styled tooltip (`ASN`, `Role` badge, `Description`, and peer count) while preserving all SVG edge/node hover highlights and `aria-label` accessibility.

## Verification

- Frontend: `tsc --noEmit`, `eslint .`, `vitest run src/features/tools/ToolResults.test.tsx` (`13/13` passed), and `vite build` passed.
- Packaged version is `1.9.7` (`installer/output/PulseMonitor-Setup.exe`).
