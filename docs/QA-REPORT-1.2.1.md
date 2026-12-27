# QA Report — 1.2.1

**Date:** 12 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,308,463 bytes
**SHA-256:** `1C593C90695E6D4340A4AB5B965EE71A8CEE2CAB2F04F7C9B95F5C5F7E9BAB78`
**Packaged version:** `1.2.1`

## Hotfix

The browser request helper forced `Content-Type: application/json` onto `FormData` uploads. FastAPI then
received no `file` field and answered **Field required** on the import preview. The helper now leaves
the content type to the browser for `FormData` and still uses JSON for ordinary bodies.

## Automated checks

| Check | Result |
|---|---|
| `npm.cmd test` | 62 passed |
| `npm.cmd run lint` | pass |
| `npm.cmd run typecheck` | pass |
| `prettier --check src` | pass |
| `npm.cmd run build` | pass |
| Import API tests | pass/skip without DB; integration suite earlier pass |
| Installer build | pass |
| Packaged `--version` | `1.2.1` |
| Installer metadata | `1.2.1.0` |

## Not verified

- Installing 1.2.1 over the user's 1.2.0 installation (needs UAC).
- Uploading the actual `hosts.csv` through the installed 1.2.1 browser UI.
- Clean-VM install/uninstall.
- 24-hour soak and v2 cutover.

The frontend regression test asserts that a `FormData` request has no JSON content type.
