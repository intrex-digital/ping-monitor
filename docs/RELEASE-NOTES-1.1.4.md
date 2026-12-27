# PulseMonitor 1.1.4

The console is now a single-page application with no sidebar, dialogs for every option, a dedicated
Logs page, and a public read-only status page.

## What changed

### Console

- One full-width top bar: **PulseMonitor**, page title, Live, **Logs**, **Public view**, **Settings**,
  **Tools**, the account and Sign out. The sidebar is gone.
- The dashboard is the console. Search, **Add Host**, **Import**, **Export** and **Reset All Ping
  Stats** sit above the numbered grid; the four buttons fill the row.
- **Add / Edit host, Import, Settings, Tools and host detail** open as centred pop-ups. Each has a
  close button, closes on Escape or a backdrop click, and is capped at 90 % of the screen height.
- The grid keeps Description, Host, Status, Latency, Sent, Received, Loss %, Last 10M Sent / Received /
  Loss %, Status Duration, Time and Edit / Delete / Reset.
- Host add, edit, delete and reset exist only in the console. The public page has no management
  actions, and every management API route still answers `401` without a session.

### Logs

- Logs is the one separate SPA page (`/logs`), with the same top bar and no sidebar.

### Public view

- `/view` needs no password. It refreshes every five seconds and shows only description, host, status,
  latency, loss and status duration.
- It is fed by the new unauthenticated `GET /api/view`, which returns no notes, groups, counters,
  settings or outage history (ADR-018).
- The sign-in page links to it.

### Layout

- The shell is fluid up to 1600 px with no fixed column, so the grid uses the full width.
- The table has a 1040 px floor and scrolls horizontally when the window is narrower; below 768 px it
  becomes cards.
- Header actions wrap, and the toolbar becomes a 2 × 2 grid on a phone.
- Dialogs are centred and scroll internally rather than running off the screen.

## Verified

- Installed in place over 1.1.3; both services Running, `/healthz` ready, hosts preserved.
- `PulseMonitor.exe --version` reports `1.1.4`.
- All 16 end-to-end smoke checks pass.
- `/api/view` answers without a session and returns both hosts; `/api/hosts` and `/api/hosts/reset`
  still answer `401` without one.
- `/`, `/logs`, `/view` and the old paths all serve the SPA and resolve client-side.
- The console, Logs, public page, Add Host dialog, Settings dialog and Import dialog were captured at
  1600 × 900; the dashboard was also checked at 390 × 844.

## Known limitations

- The installer is not code-signed; SmartScreen warns on first run.
- One administrator account, HTTP on the local network, IPv4 only.
- The public page reveals the monitored hostnames and their state to anyone who can reach the port; that
  is its purpose (ADR-018) and should be considered before exposing the port beyond a trusted network.
- A clean Windows VM, a reboot with nobody signed in, a second physical machine and the 24-hour soak
  remain release gates.
