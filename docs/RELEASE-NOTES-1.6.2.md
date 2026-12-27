# PulseMonitor 1.6.2

Settings page layout: Monitoring and Password are now two columns.

## What changed

- The Settings page uses a responsive two-column grid on wide screens.
- **Monitoring** stays in the left card; **Password** is in the right card.
- On narrow screens the cards stack vertically, preserving the existing forms and validation.
- No settings, password, backend or database behavior changed.

## Verification

- Frontend tests, typecheck, lint and production build pass.
- Packaged version is `1.6.2`.
