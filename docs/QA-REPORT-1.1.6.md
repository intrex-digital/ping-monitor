# QA Report — 1.1.6

**Date:** 12 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`, 78,233,072 bytes, SHA-256
`6ecfdd59bcb929f1fb9990f829d27138c59baf69116646a2efef6c71b8387f70`.

## Installation

Upgraded in place over 1.1.5 through the real installer.

| Check | Result |
|---|---|
| Setup | completed; `/healthz` ready |
| Services | Running, Automatic |
| Version | `1.1.6` |
| Hosts | preserved |

## Layout checks

| Check | Result |
|---|---|
| Public top bar text | `PulseMonitor` and `Go to Console` only |
| Public page title beside brand | absent |
| Signed-in top bar | brand, sections, Live, admin, Sign out; no page name |
| Settings width | form fields span the page |
| Console | still no sidebar; toolbar and grid unchanged |

The public page and Settings were captured at 1600 × 900 and the top-bar text was read from the live
DOM.

## End-to-end

`qa_smoke.py`: **16/16 passed**.

## Automated checks

| Suite | Result |
|---|---|
| Backend `pytest -m "not live"` | 290 passed |
| Backend ruff / mypy | clean |
| Frontend Vitest | 60 passed (17 files) |
| Frontend TypeScript / ESLint / Prettier | clean |
| Installer compile | successful |

## Not verified

Clean Windows VM, reboot with nobody signed in, a second physical machine, the 24-hour soak and
browser-driven E2E automation remain open.
