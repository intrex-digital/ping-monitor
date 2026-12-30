# PulseMonitor 2.0.13

Published: 2026-12-30

## Added

- Show latest device latency beside status in both site diagram and tree views.
- Include public-safe device latency in the public site hierarchy.

## Improved

- Use icon-only diagram/tree view controls with accessible labels and tooltips.
- Remove the legacy hosts table from Public Status; the page now centers on the selected site's
  groups and devices.

## Verification

- Frontend: 112 tests passed; formatting, lint, type-check and production build passed.
- Backend: 781 tests passed and 3 were deselected against a temporary PostgreSQL 17 database.
- Backend `ruff check .` and formatting checks for changed files passed.
- Repository-wide baseline checks remain non-clean: Ruff reports 26 files needing formatting, and
  mypy reports 81 existing errors across 21 files.
- Windows installer built successfully (92,494,837 bytes); packaged executable reports version
  2.0.13. SHA-256: `5272B9FB078A338720151B65BF5925B38738D3C38640FBCE074DA8EE1E082366`.
- A clean-VM install/upgrade check was not performed.
