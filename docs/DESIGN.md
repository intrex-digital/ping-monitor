# Design System

This document describes **how PulseMonitor looks and feels**. See `PRD.md` for what it does and `ARCHITECTURE.md` for how it works.

## Style

Modern, minimal and professional. This is a monitoring tool, so a problem must be visible at a glance.

- Status comes first. Colour is used mainly to show state.
- Data is dense but readable.
- No decorative gradients, glass effects or heavy shadows.
- Light and dark themes are selectable from the top bar: **Light**, **Dark** or **System**. System
  follows the operating-system preference; the choice is stored locally per browser.

## Typography

- **Interface:** Inter, bundled with the application so it works offline. Fallback: `Segoe UI, sans-serif`.
- **Logs, console output, IPs and paths:** JetBrains Mono, bundled with the application. Fallback:
  `Cascadia Mono, Consolas, monospace`.
- Use tabular numbers (`tabular-nums`) for latency and counts, so values do not shift as they update.

| Use | Size / line height | Weight |
|---|---|---|
| Page title | 24 / 32 px | 600 |
| Section title | 18 / 28 px | 600 |
| Summary number | 30 / 36 px | 600 |
| Body | 14 / 20 px | 400 |
| Table and helper text | 13 / 18 px | 400 |
| Label | 12 / 16 px | 500 |
| Code and logs | 13 / 20 px | 400, mono |

## Colors

Use these token names in code. Never write a raw colour in a component.

| Token | Light | Dark |
|---|---|---|
| `primary` | `#4F46E5` | `#818CF8` |
| `on-primary` | `#FFFFFF` | `#0F172A` |
| `background` | `#F8FAFC` | `#0B1120` |
| `surface` | `#FFFFFF` | `#111827` |
| `border` | `#E2E8F0` | `#1F2937` |
| `text` | `#0F172A` | `#E2E8F0` |
| `muted` | `#64748B` | `#94A3B8` |
| `success` | `#15803D` | `#4ADE80` |
| `warning` | `#B45309` | `#FBBF24` |
| `danger` | `#B91C1C` | `#F87171` |

`#6366F1` is the brand accent, used for icons, charts and highlights. Buttons and links in the light
theme use the darker `#4F46E5`, because white text on `#6366F1` falls just short of the accessibility
contrast minimum. The dark theme uses `#818CF8` with dark `on-primary` text.

### Status colors

| State | Text and icon | Background |
|---|---|---|
| Up | `success` | success tint |
| Down | `danger` | danger tint |
| Warning (high latency or loss) | `warning` | warning tint |
| Paused | `muted` | paused tint |

Always show the icon and the word with the colour. Never rely on colour alone.

**Warning thresholds (defaults, configurable):** latency above 150 ms, or loss above 2% over the last
5 minutes. Down takes priority over Warning.

### Planned version 2: health states and alerts

The v1 screens keep Up, Down, Warning and Paused. Version 2 (design only) adds:

- **Degraded** (amber) when a target answers but a warning rule is firing; **Unknown** (muted) when no
  sample exists or its worker is offline. Down remains red and takes priority.
- An alert badge in the grid with the highest firing severity; the target detail lists the rule,
  window and peak value.
- An **Alerts** destination with firing and resolved incidents, start/end, target, rule, peak and
  suppressed state; filters by severity and site.
- Advanced target fields (protocol, port, interval, timeout, payload, DF, DSCP, DNS timing) in an
  expandable section of the Add/Edit dialog.
- Charts read 1-minute/1-hour rollups for long ranges and raw samples for the retained window; the
  public page shows the four health states but no incident details.

None of these v2 controls is implemented in 1.1.x.

## Spacing and Shape

- Spacing scale: 4, 8, 12, 16, 24, 32 px.
- Cards and popups: **12px** radius, 1px border, 16px padding, no heavy shadow. Dialogs keep rounded
  outer corners while their content scrolls inside.
- Buttons and inputs: **8px** radius, **36px** high (44px on touch screens).
- Icons: Lucide, **18px**.
- Scrollbars are thin and theme-aware: a rounded muted thumb with a transparent track; hovering uses
  the primary colour.

## Components

### Buttons
Height 36px (44px on touch screens), 14px medium text.

| Variant | Style | Use |
|---|---|---|
| Primary | `primary` fill, `on-primary` text | Main action, one per view |
| Secondary | Surface, `control-border`, `text` | Other actions |
| Destructive | `danger` fill, `on-primary` text | Remove host, delete data |
| Ghost | No fill | Row actions |

All buttons have hover, focus, disabled and loading states.

### Forms
- Label above every field. A placeholder is not a label.
- Show errors below the field, saying what to fix: "Enter a valid IPv4 address or hostname".
- Keep entered values after an error.

### Tables
- The monitoring grid has a primary header, one thin rule per cell, alternating row tints and a
  numbered first column.
- Columns: `#`, Description, Host, Status, Latency, Sent, Received, Loss %, Last 10M Sent,
  Last 10M Received, Last 10M Loss %, Status Duration, Time, Action.
- Numbers right-aligned. Units shown: `24 ms`, `0.5%`. No reply is shown as `—`, never `0 ms`.
- Status is a coloured dot plus `UP`, `DOWN`, `PAUSED` or `WAITING`; a slow or lossy UP keeps the word
  `UP` and uses the warning colour.
- Rows must not reorder while live values update.
- The action cell offers Delete and Reset on the dashboard, and Edit, Delete and Reset on Hosts.

### Cards, dialogs and messages
- The dashboard and Hosts screens share a search field and the actions Add Host, Import, Export and
  Reset All Ping Stats; search matches the description or the host.
- Destructive actions need confirmation that names the host; Reset All also asks first.
- Success messages disappear after 4 seconds. Errors stay until dismissed.

### Charts
- Latency as a 2px `accent` line. Failed pings as red markers, with gaps in the line.
- Labelled axes and a tooltip with exact time and value.

## Layout

- One full-width top bar on every page. Signed-in navigation is grouped into **Overview**, **Monitor**,
  **Manage**, **System** and **Tools & help** menus, with the active destination highlighted. Menus
  open on click/tap, close on outside click or Escape, and remain keyboard accessible. Narrow screens
  use one expandable, categorized navigation panel. Theme, monitoring status and sign out stay in the
  utility area; the public page keeps the theme control and **Go to Console**.
- The console is a single page: Add/Edit host, Import, host detail and the confirmations are dialogs;
  Settings and Tools are pages; Export downloads a file. Only Logs, Settings and Tools are separate
  routes.
- The public status page is the landing page at `/`, read-only, with no management actions.

| Screen | Contents |
|---|---|
| Public (`/`) | Read-only description/host/status/latency/loss; Go to Console |
| Console (`/console`) | Search, Add/Import/Export/Reset All, live grid, Edit/Delete/Reset, host detail dialog |
| Logs (`/logs`) | Up/down events with filters |
| Settings (`/settings`) | Monitoring and Password side by side |
| Tools (`/tools`) | Ping, Traceroute, Pathping, NSLookup, MTR, PMTUD, TCP timing; proposed lookup panels below |
| Docs (`/docs`) | Bilingual technical and operations manual |

### Proposed lookup panels

`LOOKUP-TOOLS.md` specifies seven additional tools on the same `/tools` page; they are not implemented
yet. Each is a tab or folded section with a single input, a **Run** button and a structured result table
reusing `ToolResults`, with loading, empty, partial and error states like the existing tools.

| Panel | Result presentation |
|---|---|
| IP Lookup | Grouped sections: classification, registration, geolocation, ASN, sources; each source shows a status |
| Port Scanner | One row per port: port, state (open/closed/filtered), RTT where available; summary counts |
| MAC Lookup | Input, normalised address, vendor, match length; `locally administered`/`not found` as text |
| MX Lookup | One row per record: priority, exchange, TTL; resolver and duration in the header |
| SNTP Lookup | Key/value cards: server time, offset, delay, jitter, stratum; an explicit read-only note |
| Domain Whois | Key/value sections: registrar, dates, nameservers, status, abuse; redacted values labelled |
| BGP Information | Eight views selected by a control: ASN info, Graph v4/v6, Prefix v4/v6, Peer v4/v6, Whois |

- A disabled external tool is shown as unavailable with the reason and how to enable it, never as an
  empty result. Partial results label the failed source rather than hiding it.
- Show the data-source attribution (geolocation, OUI) in the panel footer and link it to the Docs page.
- Graph views are clearly marked as opening **bgp.he.net** in a new tab on user action; no external
  image, font or script is loaded automatically.
- Keep the same teal accent, status colours and table/card rules as the rest of the Tools page.

## UX Requirements

### Responsive
- **Under 768px:** the top bar uses a grouped menu, and table rows become cards.
- **768 to 1199px:** the monitoring table scrolls horizontally when it cannot fit.
- **1200px and above:** the full grid fits the available width; the shell has no fixed sidebar.

### States

| State | Behaviour | Example |
|---|---|---|
| Loading | Skeletons for pages, spinner inside busy buttons | |
| Empty | Say what is missing and offer the next step | "No hosts yet" with **Add host** and **Import** |
| No results | Offer to clear filters | "No hosts match" |
| Error | Say what failed and offer **Retry** | "Could not load logs" |
| Disconnected | Banner, and mark values as old | "Connection lost. Showing data from 14:32:05" |

### Accessibility
- Meet WCAG 2.1 AA.
- Everything works with the keyboard, with a visible 2px focus ring.
- Icon-only buttons have accessible names.
- Announce Up and Down changes to screen readers, not every latency update.
- Respect the reduced-motion setting.

## Rules

- Use the tokens above. No hard-coded colours in components.
- Build from shared components in `components/`.
- Show times in local time, as `10 Dec 2026, 14:32:05`.
- Use the same words everywhere: **Host**, **Up**, **Down**, **Paused**.
