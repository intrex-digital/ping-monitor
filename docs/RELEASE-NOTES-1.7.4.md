# PulseMonitor 1.7.4

Theme-aware scrollbars and fully rounded popup surfaces.

## What changed

- Scrollbars are now thin and themed: a rounded muted thumb on a transparent track, with the primary
  colour on hover.
- Applies to every scroll area: dialogs, host detail, tools output, tables and long pages.
- Dialogs now clip to the 12px card radius and scroll only their content area, so the scrollbar cannot
  square off the popup corners. Header and footer stay fixed.
- Updated `docs/DESIGN.md` with the scrollbar and popup rules.

## Verification

- Frontend tests/typecheck/lint/build pass.
- Dialog tests continue to pass.
- Packaged version is `1.7.4`.
