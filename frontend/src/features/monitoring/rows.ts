/** One row of the monitoring grid: a host plus the live counters the grid shows. */

import type { Host } from '@/types/host'
import type { HostStatus } from '@/types/monitoring'
import { lossPercent } from '@/utils/format'

export type MonitorState = 'up' | 'degraded' | 'down' | 'warning' | 'paused' | 'unknown'

export interface MonitorRow {
  host: Host
  status: HostStatus | undefined
  state: MonitorState
  rttMs: number | null
  sent: number
  received: number
  /** Total loss, or null when nothing has been sent yet. */
  loss: number | null
  sent10m: number
  received10m: number
  /** Ten-minute loss, or null when nothing has been sent yet. */
  loss10m: number | null
  durationSeconds: number | null
}

interface BuildOptions {
  hosts: readonly Host[]
  statuses: readonly HostStatus[]
  at: string | null
  warningLatencyMs: number
  warningLossPercent: number
}

/**
 * Merge the host list with the newest live snapshot.
 *
 * A disabled host is Paused; a host with no snapshot yet is Waiting rather than a false Down. The
 * warning state keeps the image's UP wording but paints the dot amber when latency or loss is high.
 */
export function buildMonitorRows({
  hosts,
  statuses,
  at,
  warningLatencyMs,
  warningLossPercent,
}: BuildOptions): MonitorRow[] {
  const live = new Map(statuses.map((status) => [status.host_id, status]))
  const takenAt = at === null ? null : Date.parse(at)

  return hosts.map((host) => {
    const status = live.get(host.id)
    const sent = status?.sent ?? 0
    const received = status?.received ?? 0
    const sent10m = status?.sent_10m ?? 0
    const received10m = status?.received_10m ?? 0

    let state: MonitorState
    if (!host.enabled) {
      state = 'paused'
    } else if (status === undefined) {
      state = 'unknown'
    } else if (status.state === 'down') {
      state = 'down'
    } else if (
      status.state === 'up' &&
      ((status.rtt_ms !== null && status.rtt_ms > warningLatencyMs) ||
        (status.loss_percent ?? 0) > warningLossPercent)
    ) {
      state = 'warning'
    } else {
      state = status.state
    }

    let durationSeconds: number | null = null
    if (status?.state_since != null && takenAt !== null) {
      durationSeconds = Math.max(0, (takenAt - Date.parse(status.state_since)) / 1000)
    }

    return {
      host,
      status,
      state,
      rttMs: status?.rtt_ms ?? null,
      sent,
      received,
      loss: lossPercent(sent, received),
      sent10m,
      received10m,
      loss10m: status?.loss_10m ?? (sent10m > 0 ? lossPercent(sent10m, received10m) : null),
      durationSeconds,
    }
  })
}
