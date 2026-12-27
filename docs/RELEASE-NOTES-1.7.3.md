# PulseMonitor 1.7.3

Top bar: remove the live pause control and keep Live/Offline as status only.

## What changed

- Removed the live on/off toggle and its paused state.
- **Live / Offline** is now a non-clickable indicator again, with a tooltip explaining a reconnect.
- Removed the username from the top bar remains unchanged from 1.7.2.
- The theme control (Light / Dark / System) remains.
- Removed the unused live-pause provider/state code and its test.

## Verification

- Full frontend test suite/typecheck/lint/build pass.
- Packaged version is `1.7.3`.
