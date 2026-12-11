/** Formatting shared by the screens, so a time or a duration looks the same everywhere. */

/** DESIGN.md: times are shown in local time as `10 Dec 2026, 14:32:05`. */
export function formatTime(iso: string): string {
  const date = new Date(iso)

  return date.toLocaleString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  })
}

/** A shorter form for a chart axis or a table cell. */
export function formatShortTime(iso: string): string {
  return new Date(iso).toLocaleTimeString('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  })
}

/**
 * A duration in words: seconds under a minute, then minutes and seconds, then hours and minutes.
 * An outage that is still running has no end, so the caller passes how long it has run so far.
 */
export function formatDuration(seconds: number | null): string {
  if (seconds === null || Number.isNaN(seconds)) {
    return '—'
  }

  const total = Math.max(0, Math.round(seconds))

  if (total < 60) {
    return `${String(total)} s`
  }

  if (total < 3600) {
    const minutes = Math.floor(total / 60)
    const remainder = total % 60
    return remainder === 0
      ? `${String(minutes)} min`
      : `${String(minutes)} min ${String(remainder)} s`
  }

  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  return minutes === 0 ? `${String(hours)} h` : `${String(hours)} h ${String(minutes)} min`
}

/** `24 ms`, or `—` when there is no reply. Never `0 ms` for "no answer" (DESIGN.md). */
export function formatLatency(rttMs: number | null): string {
  return rttMs === null ? '—' : `${Math.round(rttMs).toString()} ms`
}

export function formatPercent(value: number): string {
  return `${value.toFixed(1)}%`
}

/** A plain clock for a grid cell, in local time: `23:24:07`. */
export function formatClock(iso: string): string {
  return new Date(iso).toLocaleTimeString('en-GB', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  })
}

/** The stopwatch the status-duration column shows: `00:00:36`, `01:02:03`. */
export function formatStopwatch(seconds: number | null): string {
  if (seconds === null || Number.isNaN(seconds)) {
    return '—'
  }

  const total = Math.max(0, Math.floor(seconds))
  const hours = Math.floor(total / 3600)
  const minutes = Math.floor((total % 3600) / 60)
  const remainder = total % 60
  return [hours, minutes, remainder].map((part) => String(part).padStart(2, '0')).join(':')
}

/** Total packet loss from two counters, or null when nothing has been sent. */
export function lossPercent(sent: number, received: number): number | null {
  if (sent <= 0) {
    return null
  }
  return Math.max(0, ((sent - received) / sent) * 100)
}
