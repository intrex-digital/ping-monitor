# PulseMonitor 2.0.17

Published: 2026-12-31

## Changed

- Device rows now show latency on the left and the Up/Down status badge on the right.

## Verification

- Frontend tests, lint, typecheck, and production build pass.
- The Windows installer builds successfully and the packaged executable reports version 2.0.17.
- Installer size: 92,484,091 bytes. SHA-256:
  `808CE82DFB092DBD345E6A93D25CC73F32C28BAEA809738C6640B6CB5C930375`.
- The OUI registry refresh could not verify TLS, so the installer retains the bundled OUI data.
- A clean-VM installation/upgrade check was not performed.
