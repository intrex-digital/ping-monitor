# PulseMonitor 1.5.1

Fix the corrupted text in the web UI.

## What changed

- Removed mojibake and byte-order marks from SPA source strings.
- Replaced corrupted em dashes, ellipses, middle dots and curly quotes with plain ASCII punctuation.
- Corrected the dashboard empty-search message and the path-diagnostics summary line.
- This is a display-only fix; monitoring, alerts and incident behavior are unchanged.

## Verification

- UI source contains no non-ASCII bytes.
- Frontend tests, typecheck, lint, formatting and production build pass.
- Packaged version is `1.5.1`.
