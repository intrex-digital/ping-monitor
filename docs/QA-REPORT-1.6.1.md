# QA Report — 1.6.1

**Date:** 13 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,625,123 bytes
**SHA-256:** `AF1DC42B432C1912195D79FDBFEA1559273BCED265A76953D6A9E1D742E519E5`
**Packaged version:** `1.6.1`

## Checks

| Check | Result |
|---|---|
| `/docs/*.png` served as `image/png` | pass |
| Docs images render in browser | pass |
| SPA fallback for `/docs` | pass |
| API 404 behaviour unchanged | pass |
| Frontend tests/typecheck/lint/build | pass |
| Installer build | pass |
| Packaged `--version` | `1.6.1` |

## Notes

This is a delivery fix: the screenshots were already bundled, but the API catch-all returned HTML for
their paths. The installer remains unsigned.
