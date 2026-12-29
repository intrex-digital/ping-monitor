# PulseMonitor 2.0.10

Published: 2026-12-30

## Fixed

- Apply assigned site access consistently to operator and viewer resources, including live status.
- Keep tool-run snapshots and streamed results private to the user who started each run.
- Show query failures and retry actions instead of leaving affected module data unexplained.
- Fix managed-prefix API failures by normalizing PostgreSQL CIDR values before serialization.

## Improved

- Complete user update/delete and two-factor authentication management.
- Link targets to prefilled diagnostics and connect the legacy subnet tools to full IPAM.
- Update architecture and module audit documentation to reflect implemented behavior.
- Upgrade AsyncSSH to 2.25.0 to address upstream SSH protocol vulnerabilities.

## Verification

- Backend suite passed; frontend suite passed (28 files, 104 tests) and production build passed.
- The CIDR normalization unit regression passed. PostgreSQL-backed tests were skipped locally because
  no test database was available.
- Frontend lint, typecheck and formatting checks passed; Ruff passed for the changed backend files.
- Repository-wide mypy and Ruff formatting checks still report pre-existing findings outside this
  release's changes.
- Windows installer compiled successfully; the packaged executable reports version `2.0.10`.
- Installer SHA-256: `C513A6C0623D6241AF0DDA7236756BE8DF5B8C5DE337C5420342D09426AD3263`.
- The dependency audit still flags Pillow 13.0.0 (CVE-2026-137940); the fix requires Pillow 13.1.0,
  which is not yet available. The app does not call Pillow's affected ImageMath operators or accept
  TIFF images; Pillow is included transitively by ReportLab for PDF exports.
