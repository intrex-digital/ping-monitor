# Design System

This document describes **how PingMonitor looks and feels**. See `PRD.md` for what it does and `ARCHITECTURE.md` for how it works.

## Style

Modern, minimal and professional. This is a monitoring tool, so a problem must be visible at a glance.

- Status comes first. Colour is used mainly to show state.
- Data is dense but readable.
- No decorative gradients, glass effects or heavy shadows.
- One light theme in version 1.

## Typography

- **Interface:** Inter, bundled with the application so it works offline. Fallback: `Segoe UI, sans-serif`.
- **IP addresses and tool output:** `Cascadia Mono, Consolas, monospace`.
- Use tabular numbers (`tabular-nums`) for latency and counts, so values do not shift as they update.

| Use | Size / line height | Weight |
|---|---|---|
| Page title | 24 / 32 px | 600 |
| Section title | 18 / 28 px | 600 |
| Summary number | 30 / 36 px | 600 |
| Body and tables | 14 / 20 px | 400 |
| Labels and helper text | 12 / 16 px | 500 |

## Colors

| Token | Value | Use |
|---|---|---|
| `primary` | `#4F46E5` | Primary buttons, links, active navigation |
| `primary-hover` | `#4338CA` | Hover |
| `accent` | `#6366F1` | Focus ring, chart line, highlights |
| `background` | `#F8FAFC` | Page |
| `surface` | `#FFFFFF` | Cards, tables, dialogs |
| `border` | `#E2E8F0` | Card and table dividers |
| `control-border` | `#64748B` | Inputs and checkboxes |
| `text` | `#0F172A` | Main text |
| `muted` | `#64748B` | Secondary text |

`#6366F1` is not used behind small white text: its contrast is 4.47:1, just under the 4.5:1 minimum.

### Status colors

| State | Text and icon | Background | Icon |
|---|---|---|---|
| Up | `#15803D` | `#F0FDF4` | Check circle |
| Down | `#B91C1C` | `#FEF2F2` | X circle |
| Warning (high latency or loss) | `#B45309` | `#FFFBEB` | Triangle |
| Paused | `#475569` | `#F1F5F9` | Pause |

Always show the icon and the word with the colour. Never rely on colour alone.

**Warning thresholds (defaults, configurable):** latency above 150 ms, or loss above 2% over the last 5 minutes. Down takes priority over Warning.

## Spacing and Shape

- Spacing scale: 4, 8, 12, 16, 24, 32 px.
- Card radius: **12px**. Buttons and inputs: **8px**. Badges: fully rounded.
- Card padding: 16px, with a 1px border and a very light shadow.
- Icons: Lucide, 16px in tables and buttons, 20px in navigation.

## Components

### Buttons
Height 36px (44px on touch screens), 14px medium text.

| Variant | Style | Use |
|---|---|---|
| Primary | `primary` fill, white text | Main action, one per view |
| Secondary | White, `control-border`, dark text | Other actions |
| Destructive | `#B91C1C` fill, white text | Remove host, delete data |
| Ghost | No fill | Row actions |

All buttons have hover, focus, disabled and loading states.

### Forms
- Label above every field. A placeholder is not a label.
- Show errors below the field, saying what to fix: "Enter a valid IPv4 address or hostname".
- Keep entered values after an error.

### Tables
- Row height 44px, sticky header, sortable columns.
- Numbers right-aligned. Units shown: `24 ms`, `0.5%`.
- No reply is shown as `—`, never `0 ms`.
- Rows must not reorder while live values update, unless the user sorts again.

### Cards, dialogs and messages
- Summary cards: Total, Up, Down, Warning, Paused. Selecting one filters the host list.
- Destructive actions need confirmation that names the host.
- Success messages disappear after 4 seconds. Errors stay until dismissed.

### Charts
- Latency as a 2px `accent` line. Failed pings as red markers, with gaps in the line.
- Labelled axes and a tooltip with exact time and value.

## Layout

- Left sidebar: Dashboard, Hosts, Logs, Tools, Settings.
- Top bar: page title, connection indicator, account menu.

| Screen | Contents |
|---|---|
| Login | Password form |
| Dashboard | Summary cards, live host table |
| Hosts | Add, edit, remove, import |
| Host detail | Status, statistics, latency chart, event history |
| Logs | Up/down events with filters |
| Tools | Ping and traceroute with filterable output |
| Settings | Interval, timeout, thresholds, password |

## UX Requirements

### Responsive
- **Under 768px:** sidebar becomes a menu, and table rows become cards.
- **768 to 1199px:** icon-only sidebar.
- **1200px and above:** full layout.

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
