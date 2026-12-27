# PulseMonitor 1.1.5

The public status page is now the landing page, Settings is a real page, and every screen shares one
top bar.

## What changed

### The landing page is public

- Opening `http://<machine>:59698/` shows the read-only status page. No password is asked.
- **Go to Console** replaces the sign-in link. It opens `/console`; a visitor without a session is
  sent to the sign-in page and returned to the console afterwards.
- The public page refreshes every five seconds and shows only description, host, status, latency, loss
  and status duration. It cannot change anything.
- `/view` remains as an alias and redirects to `/`.
- The public page no longer opens the authenticated live WebSocket; it polls `GET /api/view`.

### Settings is a page

- `/settings` is a full page like Logs, with the same top bar. The Settings dialog is gone.
- Tools also became a page (`/tools`) so every section is reachable from the shared bar.

### One top bar everywhere

Every page — public status, console, Logs, Settings, Tools and sign-in — uses the same header:

```
PulseMonitor   <page title>   Public  Console  Logs  Settings  Tools   [Go to Console | Live admin Sign out]
```

The active section is highlighted. The public variant shows **Go to Console**; the signed-in variant
shows the live indicator, account and Sign out.

### Layout

- The console is still a single page with no sidebar: the four action buttons sit above the grid and
  Add/Edit, Import, host detail and the confirmations are dialogs.
- Settings and Tools are capped at a readable width instead of stretching across a large monitor.
- The grid keeps its full width at desktop size, scrolls below 1040 px and becomes cards below 768 px.

## Verified

- Installed in place over 1.1.4; both services Running, `/healthz` ready, hosts preserved.
- `PulseMonitor.exe --version` reports `1.1.5`.
- `/` renders the public page; `/console`, `/logs`, `/settings` and `/tools` render the console pages;
  `/view` redirects to `/`.
- `GET /api/view` answers without a session; `/api/hosts` and `/api/hosts/reset` still answer `401`.
- All 16 end-to-end smoke checks pass.
- Public, console and Settings pages were captured at 1600 × 900; the top bar and constrained Settings
  page were checked on screen.

## Known limitations

- The installer is not code-signed; SmartScreen warns on first run.
- One administrator account, HTTP on the local network, IPv4 only.
- The public page reveals host names and state to anyone who can reach the port (ADR-018).
- A clean Windows VM, a reboot with nobody signed in, a second physical machine and the 24-hour soak
  remain release gates.
