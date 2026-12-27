# PulseMonitor 1.1.6

Small layout corrections to the shared top bar and the full-width pages.

## What changed

- The top bar now shows only the **PulseMonitor** brand. The page name that sat beside it (Dashboard,
  Public status, Settings, …) is gone; the active section in the navigation is the page identity.
- The public top bar contains only the brand and **Go to Console**. The Public / Console / Logs /
  Settings / Tools links are not shown to an anonymous visitor.
- **Settings** and **Tools** use the full page width again instead of a capped column.
- The signed-in top bar is unchanged: Public, Console, Logs, Settings, Tools, Live, account and Sign out.

## Verified

- Installed in place over 1.1.5; both services Running, `/healthz` ready, hosts preserved.
- `PulseMonitor.exe --version` reports `1.1.6`.
- Public page at `/`: top bar text is exactly **PulseMonitor** and **Go to Console**.
- Settings at `/settings`: fields span the page width.
- All 16 end-to-end smoke checks pass.

## Known limitations

- The installer is not code-signed; SmartScreen warns on first run.
- One administrator account, HTTP on the local network, IPv4 only.
- The public page reveals host names and state to anyone who can reach the port (ADR-018).
- A clean Windows VM, a reboot with nobody signed in, a second physical machine and the 24-hour soak
  remain release gates.
