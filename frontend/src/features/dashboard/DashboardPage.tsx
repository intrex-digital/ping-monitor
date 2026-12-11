import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

import { AppLayout } from '@/app/AppLayout'
import { Badge, Button, Card } from '@/components'
import { useHosts } from '@/features/hosts/useHosts'
import { useLiveStatus } from '@/features/live/useLiveStatus'
import { useSettings } from '@/features/settings/useSettings'
import type { Host } from '@/types/host'
import type { HostLiveState } from '@/types/monitoring'
import { formatLatency, formatShortTime } from '@/utils/format'

type RowState = HostLiveState | 'warning' | 'unknown'
type Filter = 'all' | 'up' | 'down' | 'warning' | 'paused'

interface Row {
  host: Host
  state: RowState
  rttMs: number | null
  failures: number
}

const FILTERS: { value: Filter; label: string }[] = [
  { value: 'all', label: 'Total' },
  { value: 'up', label: 'Up' },
  { value: 'down', label: 'Down' },
  { value: 'warning', label: 'Warning' },
  { value: 'paused', label: 'Paused' },
]

const TONE: Record<RowState, 'up' | 'down' | 'warning' | 'paused' | 'neutral'> = {
  up: 'up',
  down: 'down',
  warning: 'warning',
  paused: 'paused',
  unknown: 'neutral',
}

const WORD: Record<RowState, string> = {
  up: 'Up',
  down: 'Down',
  warning: 'Warning',
  paused: 'Paused',
  unknown: 'Waiting',
}

export function DashboardPage() {
  const hosts = useHosts()
  const settings = useSettings()
  const { snapshot, isConnected } = useLiveStatus()
  const [filter, setFilter] = useState<Filter>('all')

  const warningMs = settings.data?.warning_latency_ms ?? 150

  const rows = useMemo<Row[]>(() => {
    const live = new Map((snapshot?.hosts ?? []).map((status) => [status.host_id, status]))

    return (hosts.data ?? []).map((host) => {
      if (!host.enabled) {
        return { host, state: 'paused', rttMs: null, failures: 0 }
      }

      const status = live.get(host.id)
      if (status === undefined) {
        return { host, state: 'unknown', rttMs: null, failures: 0 }
      }

      const warns = status.state === 'up' && status.rtt_ms !== null && status.rtt_ms > warningMs

      return {
        host,
        state: warns ? 'warning' : status.state,
        rttMs: status.rtt_ms,
        failures: status.failures,
      }
    })
  }, [hosts.data, snapshot, warningMs])

  const counts = useMemo(() => {
    const total = rows.length
    return {
      total,
      up: rows.filter((row) => row.state === 'up').length,
      down: rows.filter((row) => row.state === 'down').length,
      warning: rows.filter((row) => row.state === 'warning').length,
      paused: rows.filter((row) => row.state === 'paused').length,
    }
  }, [rows])

  const visible = filter === 'all' ? rows : rows.filter((row) => row.state === filter)

  return (
    <AppLayout title="Dashboard">
      <div className="flex flex-col gap-4">
        {!isConnected && snapshot !== null ? (
          <p className="rounded-card border border-status-warning bg-status-warning-bg px-3 py-2 text-body text-status-warning">
            Connection lost. Showing data from {formatShortTime(snapshot.at)}.
          </p>
        ) : null}

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {FILTERS.map((option) => {
            const value =
              option.value === 'all' ? counts.total : counts[option.value as keyof typeof counts]

            return (
              <button
                key={option.value}
                type="button"
                onClick={() => setFilter(option.value)}
                aria-pressed={filter === option.value}
                className="text-left"
              >
                <Card
                  className={
                    filter === option.value ? 'ring-2 ring-accent' : 'hover:bg-background'
                  }
                >
                  <p className="text-label font-medium text-muted">{option.label}</p>
                  <p className="text-summary tabular-nums">{value}</p>
                </Card>
              </button>
            )
          })}
        </div>

        {hosts.isPending ? <p className="text-body text-muted">Loading hosts…</p> : null}

        {hosts.isError ? (
          <div className="flex flex-col items-start gap-3">
            <p className="text-body text-status-down">Could not load the hosts.</p>
            <Button variant="secondary" onClick={() => void hosts.refetch()}>
              Retry
            </Button>
          </div>
        ) : null}

        {hosts.isSuccess && hosts.data.length === 0 ? (
          <Card>
            <p className="text-body">No hosts yet. Add one, or import a list.</p>
            <Link
              to="/hosts"
              className="mt-3 inline-flex h-9 items-center rounded-control bg-primary px-3 text-body text-white"
            >
              Go to hosts
            </Link>
          </Card>
        ) : null}

        {visible.length > 0 ? (
          <div className="overflow-x-auto rounded-card border border-border bg-surface">
            <table className="w-full border-collapse text-body">
              <thead>
                <tr>
                  {['Host', 'Address', 'State', 'Latency'].map((heading) => (
                    <th
                      key={heading}
                      scope="col"
                      className="sticky top-0 z-10 bg-surface px-3 text-left text-label font-medium text-muted"
                    >
                      {heading}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {visible.map((row) => (
                  <tr key={row.host.id} className="h-11 border-b border-border last:border-0">
                    <td className="px-3">
                      <Link
                        to={`/hosts/${String(row.host.id)}`}
                        className="text-primary underline-offset-2 hover:underline"
                      >
                        {row.host.name}
                      </Link>
                    </td>
                    <td className="px-3 font-mono">{row.host.address}</td>
                    <td className="px-3">
                      <Badge tone={TONE[row.state]}>{WORD[row.state]}</Badge>
                    </td>
                    <td className="px-3 text-right tabular-nums">
                      {formatLatency(row.rttMs)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}

        {hosts.isSuccess && hosts.data.length > 0 && visible.length === 0 ? (
          <Card>
            <p className="text-body">No hosts match.</p>
            <Button variant="secondary" className="mt-3" onClick={() => setFilter('all')}>
              Clear filters
            </Button>
          </Card>
        ) : null}
      </div>
    </AppLayout>
  )
}
