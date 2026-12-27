import { useState } from 'react'

import { AppLayout } from '@/app/AppLayout'
import { Badge, Button, Card } from '@/components'
import { useEvents } from '@/features/history/useHistory'
import { useHosts } from '@/features/hosts/useHosts'
import { formatDuration, formatTime } from '@/utils/format'

const SELECT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body text-ink'

type EventStateFilter = 'all' | 'open' | 'closed'

export function LogsPage() {
  const [hostId, setHostId] = useState<string>('all')
  const [state, setState] = useState<EventStateFilter>('all')

  const hosts = useHosts()
  const events = useEvents({
    hostId: hostId === 'all' ? undefined : Number(hostId),
    state: state === 'all' ? undefined : state,
    limit: 200,
  })

  const openCount = events.data?.filter((entry) => entry.up_at === null).length ?? 0

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-section-title">Logs</h1>
            <p className="text-label text-muted">
              Outage history ({openCount} open outage{openCount === 1 ? '' : 's'} in current view).
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <label className="flex items-center gap-1 text-label">
              Host
              <select
                className={SELECT}
                value={hostId}
                onChange={(event) => setHostId(event.target.value)}
              >
                <option value="all">All hosts</option>
                {(hosts.data ?? []).map((host) => (
                  <option key={host.id} value={String(host.id)}>
                    {host.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="flex items-center gap-1 text-label">
              State
              <select
                className={SELECT}
                value={state}
                onChange={(event) => setState(event.target.value as EventStateFilter)}
              >
                <option value="all">All</option>
                <option value="open">Open</option>
                <option value="closed">Closed</option>
              </select>
            </label>

            <Button variant="secondary" onClick={() => void events.refetch()}>
              Refresh
            </Button>
          </div>
        </div>

        {events.isPending ? <p className="text-body text-muted">Loading logs...</p> : null}
        {events.isError ? (
          <Card>
            <p className="text-body text-status-down">Could not load event logs.</p>
            <Button variant="secondary" className="mt-2" onClick={() => void events.refetch()}>
              Retry
            </Button>
          </Card>
        ) : null}
        {events.isSuccess && events.data.length === 0 ? (
          <Card>
            <p className="text-body text-muted">No outage events match this filter.</p>
          </Card>
        ) : null}

        {events.isSuccess && events.data.length > 0 ? (
          <div className="overflow-x-auto rounded-card border border-grid-border bg-surface">
            <table className="w-full min-w-[720px] border-collapse text-body">
              <thead>
                <tr className="bg-grid-header text-grid-header-text">
                  {['Host', 'State', 'Down at', 'Up at', 'Duration'].map((heading) => (
                    <th
                      key={heading}
                      className="border-r border-white/25 px-2.5 py-2 text-left text-label last:border-r-0"
                    >
                      {heading}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {events.data.map((entry) => (
                  <tr
                    key={entry.id}
                    className="h-10 border-b border-grid-border last:border-b-0 even:bg-grid-stripe"
                  >
                    <td className="px-2.5">{entry.host_name}</td>
                    <td className="px-2.5">
                      {entry.up_at === null ? (
                        <Badge tone="down">Open</Badge>
                      ) : (
                        <Badge tone="up">Closed</Badge>
                      )}
                    </td>
                    <td className="px-2.5 tabular-nums">{formatTime(entry.down_at)}</td>
                    <td className="px-2.5 tabular-nums">
                      {entry.up_at === null ? '-' : formatTime(entry.up_at)}
                    </td>
                    <td className="px-2.5 tabular-nums">
                      {entry.duration_seconds === null
                        ? 'ongoing'
                        : formatDuration(entry.duration_seconds)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
    </AppLayout>
  )
}
