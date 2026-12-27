# PulseMonitor 1.7.1

Light / Dark / System theme control.

## What changed

- Added a three-state theme control in the shared top bar:
  - **Light** forces the light tokens.
  - **Dark** forces the dark tokens.
  - **System** follows the operating-system preference.
- The choice is saved as `pulsemonitor-theme` in the browser and restored on the next visit.
- The theme is applied by an inline bootstrap script before React paints, preventing a light flash
  for dark-mode users.
- Removed the previous media-query-only dark mode in favour of the explicit `data-theme` selector.
- Theme buttons are 36px high with 18px Lucide icons and use the primary/on-primary tokens.
- Updated `docs/DESIGN.md` to document the control.

## Verification

- ThemeToggle tests: switching to dark/light updates the document theme and persists the choice.
- Full frontend test suite, typecheck, lint and production build pass.
- Packaged version is `1.7.1`.
