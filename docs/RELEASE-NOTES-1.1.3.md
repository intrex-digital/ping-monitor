# PulseMonitor 1.1.3

The dashboard and the Hosts screen now use the numbered monitoring grid and the muted-teal theme from
the reference design.

## What changed

### Dashboard and Hosts

- A numbered grid with **Description**, **Host**, **Status**, **Latency**, **Sent**, **Received**,
  **Loss %**, **Last 10M Sent**, **Last 10M Received**, **Last 10M Loss %**, **Status Duration**,
  **Time** and an **Action** cell.
- Status is a coloured dot plus `UP`, `DOWN`, `PAUSED` or `WAITING`; a host that replies slowly or
  drops packets keeps the `UP` word and turns amber.
- One toolbar on both screens: search by host or description, **Add Host**, **Import**, **Export** and
  **Reset All Ping Stats**.
- Each row offers **Delete** and **Reset**; Hosts also offers **Edit**.
- **Export** downloads the same columns as CSV.
- **Reset** deletes that host's stored results and hourly summaries and starts its counters again;
  **Reset All** does the same for every host. Hosts and the up/down log are kept.
- The status duration restarts when the visible state changes or when statistics are reset.
- The reference teal (`#3F7F8C`) is now the primary accent: buttons, links, active navigation, focus
  ring and the grid header. The darker hover (`#336A75`) keeps 6.07:1 contrast.

### Engine and API

- The state tracker keeps totals and a ten-minute window per host, plus when the displayed state
  began; the live snapshot carries `sent`, `received`, `sent_10m`, `received_10m`, `loss_10m` and
  `state_since`.
- `GET /api/hosts/export` returns the grid as CSV.
- `POST /api/hosts/{id}/reset` and `POST /api/hosts/reset` clear results and counters.
- Upgrading no longer fails because the running service already holds the chosen port.

## Verified

- Upgraded **in place** from 1.1.2 on this machine; both services stayed `Running`, `/healthz` reports
  ready, and the two existing hosts were preserved.
- `PulseMonitor.exe --version` reports `1.1.3`.
- All **16** end-to-end smoke checks pass.
- The CSV export contained the new columns and live values.
- Resetting a host answered `204` and its status duration restarted from zero.
- The served stylesheet contains `--color-primary:#3f7f8c` and no indigo.
- The result was checked on screen: the grid and teal theme match the reference.

## Install or upgrade

Run **PulseMonitor-Setup.exe** as administrator. An existing 1.1.x installation is upgraded in place,
with the database backed up first; hosts and history are kept.

## Known limitations

- The installer is not code-signed; SmartScreen warns on first run.
- One administrator account, HTTP on the local network, IPv4 only.
- A clean Windows VM, a reboot with nobody signed in, a second physical machine and the 24-hour soak
  remain release gates (`docs/RELEASING.md`).
