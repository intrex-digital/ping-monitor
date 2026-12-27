# PulseMonitor 1.6.0

In-app technical documentation and operations manual, in English and easy Bangla.

## What changed

- Added a **Docs** destination to the signed-in top bar and `/docs`.
- Added an eight-section manual following the supplied template:
  document control, requirements, installation, UI overview, workflows, technical architecture,
  troubleshooting/FAQ and support/escalation.
- Every section has an English version and a Bangla version with a language switch.
- Added real screenshots for the login page, public status page, targets, alerts and tools.
- Added a print / save-as-PDF action.
- The manual documents the current architecture, probe/tool behavior, incident lifecycle, safety
  limits, backup/upgrade checks and common failure signatures.

## Verification

- Frontend tests, typecheck, lint and production build pass.
- Both language views checked in a browser; Bangla renders correctly.
- Screenshots are bundled under `/docs/`.
- Packaged version is `1.6.0`.

## Limitations

- Screenshots use a demonstration dataset for the authenticated pages; the public screenshot uses the
  installed instance.
- Documentation is in the application and printable; no separate Word export is generated.
- Installer remains unsigned and requires UAC.
