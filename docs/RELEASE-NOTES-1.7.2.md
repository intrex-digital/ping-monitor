# PulseMonitor 1.7.2

Top-bar cleanup and a real live-update toggle.

## What changed

- Removed the signed-in username from the top bar.
- Turned the previous Live/Offline indicator into a button:
  - **Live** or **Offline** when updates are enabled.
  - **Paused** after clicking it.
  - Clicking again reconnects and resumes updates.
- Pausing closes the live WebSocket; it does not sign out or change any data.
- The button exposes `aria-pressed` and Pause/Resume labels for assistive technology.

## Verification

- Live store test: pausing closes the socket and resuming opens a new one.
- Full frontend test suite/typecheck/lint/build pass.
- Packaged version is `1.7.2`.
