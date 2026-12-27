# PulseMonitor 1.7.0

Design-system update: indigo tokens, bundled JetBrains Mono, light/dark themes and tighter type.

## What changed

- Adopted the supplied semantic token set:
  - `primary` `#4F46E5` light / `#818CF8` dark
  - `on-primary`, `background`, `surface`, `border`, `text`, `muted`,
    `success`, `warning`, `danger`
  - brand accent `#6366F1`
- Added a dark theme driven by the operating-system preference.
- Bundled **JetBrains Mono** for logs, console output, IPs and paths; Inter remains the interface font.
- Added 13/18 table and helper typography; body stays 14/20 and labels 12/16.
- Icons standardised at 18px.
- Controls stay 36px high with 8px radius; cards use 12px radius, 16px padding, 1px border and no
  heavy shadow.
- Replaced white action text with the `on-primary` token for light/dark contrast.
- Settings remains a two-column Monitoring/Password layout.
- Updated `docs/DESIGN.md` with the new tokens and theme rules.

## Verification

- Light and dark views checked in a browser.
- Frontend tests/typecheck/lint/build pass.
- Bundled Inter and JetBrains Mono assets present in the production CSS.
- Packaged version is `1.7.0`.
