# PulseMonitor 1.6.4

Keep the public status page limited to hosts added on the Console.

## What changed

- The public `/api/view` endpoint no longer reads the advanced `targets` table.
- It always reads the Console/legacy `hosts` table and the local engine statuses for those hosts.
- Creating a Target in the Targets page no longer makes it appear on the public status page.
- Targets remain visible inside the authenticated Targets page for v2 diagnostics.

This aligns the public page with the Console-managed host list until the planned v2 cutover.

## Verification

- Public-view test confirms a Target is not returned publicly.
- Existing public-view test still returns only Console hosts and status fields.
- Frontend tests/typecheck/lint/build and installer build pass.
- Packaged version is `1.6.4`.
