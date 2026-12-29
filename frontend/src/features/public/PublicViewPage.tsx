import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import { PublicTopBar } from '@/app/TopBar'
import { Button } from '@/components'
import { SiteGroupDiagram } from '@/features/inventory/SiteGroupDiagram'
import { fetchPublicStatus } from '@/services/publicStatus'
import type { PublicHost, PublicState } from '@/types/publicStatus'
import { formatClock, formatLatency, formatPercent, formatStopwatch } from '@/utils/format'

const LABEL: Record<PublicState, string> = {
  up: 'UP',
  degraded: 'DEGRADED',
  down: 'DOWN',
  paused: 'PAUSED',
  unknown: 'UNKNOWN',
}

const DOT: Record<PublicState, string> = {
  up: 'bg-status-up',
  degraded: 'bg-status-warning',
  down: 'bg-status-down',
  paused: 'bg-status-paused',
  unknown: 'bg-muted',
}

const TEXT: Record<PublicState, string> = {
  up: 'text-status-up',
  degraded: 'text-status-warning',
  down: 'text-status-down',
  paused: 'text-status-paused',
  unknown: 'text-muted',
}

function Status({ state }: { state: PublicState }) {
  return (
    <span className={`inline-flex items-center gap-1.5 font-medium ${TEXT[state]}`}>
      <span aria-hidden="true" className={`size-2.5 rounded-full ${DOT[state]}`} />
      {LABEL[state]}
    </span>
  )
}

function duration(host: PublicHost, at: string): number | null {
  if (host.state_since === null) {
    return null
  }
  return Math.max(0, (Date.parse(at) - Date.parse(host.state_since)) / 1000)
}

/** A read-only page anyone on the network can open, with no navigation into the console. */
export function PublicViewPage() {
  const [selectedSiteId, setSelectedSiteId] = useState('')
  const status = useQuery({
    queryKey: ['public-status'],
    queryFn: fetchPublicStatus,
    refetchInterval: 5000,
    retry: 1,
  })

  const hosts = status.data?.hosts ?? []
  const at = status.data?.at ?? null

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <PublicTopBar />

      <main className="mx-auto w-full max-w-[1600px] flex-1 p-3 sm:p-4 lg:p-5">
        <p className="mb-3 flex flex-wrap items-center gap-3 text-label text-muted">
          {at !== null ? <span>Updated {formatClock(at)}</span> : null}
          <span className="flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className={`size-2 rounded-full ${status.isError ? 'bg-status-down' : 'bg-status-up'}`}
            />
            {status.isError ? 'Reconnecting' : 'Refreshes every 5 s'}
          </span>
        </p>

        {status.isPending ? (
          <p className="text-body text-muted">Loading the host status...</p>
        ) : null}

        {status.isError ? (
          <div className="flex flex-col items-start gap-3">
            <p className="text-body text-status-down">The status could not be loaded.</p>
            <Button variant="secondary" onClick={() => void status.refetch()}>
              Retry
            </Button>
          </div>
        ) : null}

        {status.isSuccess ? (
          <div className="mb-4">
            <SiteGroupDiagram
              sites={status.data.sites ?? []}
              groups={status.data.groups ?? []}
              targets={(status.data.targets ?? []).map((target) => ({
                id: target.id,
                name: target.name,
                status: target.status,
              }))}
              memberships={status.data.memberships ?? []}
              selectedSiteId={selectedSiteId}
              onSiteChange={setSelectedSiteId}
              targetsLoading={false}
              emptySitesMessage="No sites have been configured for public monitoring."
            />
          </div>
        ) : null}

        {status.isSuccess && hosts.length === 0 ? (
          <div className="rounded-card border border-border bg-surface p-6">
            <p className="text-body">No hosts have been added yet.</p>
          </div>
        ) : null}

        {hosts.length > 0 ? (
          <>
            <div className="hidden overflow-x-auto rounded-card border border-grid-border bg-surface md:block">
              <table className="w-full min-w-[720px] border-collapse text-body">
                <caption className="sr-only">Public host status, read only</caption>
                <thead>
                  <tr className="bg-grid-header text-grid-header-text">
                    {[
                      '#',
                      'Description',
                      'Host',
                      'Status',
                      'Latency',
                      'Loss %',
                      'Status Duration',
                      'Time',
                    ].map((heading) => (
                      <th
                        key={heading}
                        scope="col"
                        className="border-r border-white/25 px-3 py-2 text-left text-label font-semibold last:border-r-0"
                      >
                        {heading}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {hosts.map((host, index) => (
                    <tr
                      key={host.id}
                      className="h-10 border-b border-grid-border even:bg-grid-stripe last:border-b-0"
                    >
                      <td className="border-r border-grid-border px-3 text-label text-muted">
                        {index + 1}
                      </td>
                      <td className="border-r border-grid-border px-3">{host.description}</td>
                      <td className="border-r border-grid-border px-3 font-mono">{host.host}</td>
                      <td className="border-r border-grid-border px-3">
                        <Status state={host.state} />
                      </td>
                      <td className="border-r border-grid-border px-3 tabular-nums">
                        {formatLatency(host.rtt_ms)}
                      </td>
                      <td className="border-r border-grid-border px-3 tabular-nums">
                        {formatPercent(host.loss_percent)}
                      </td>
                      <td className="border-r border-grid-border px-3 tabular-nums">
                        {at === null ? '-' : formatStopwatch(duration(host, at))}
                      </td>
                      <td className="px-3 tabular-nums">{at === null ? '-' : formatClock(at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <ul className="flex flex-col gap-2 md:hidden">
              {hosts.map((host, index) => (
                <li key={host.id} className="rounded-card border border-grid-border bg-surface p-3">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate font-medium">
                        <span className="mr-1.5 text-muted">{index + 1}</span>
                        {host.description}
                      </p>
                      <p className="truncate font-mono text-label text-muted">{host.host}</p>
                    </div>
                    <Status state={host.state} />
                  </div>
                  <div className="mt-2 flex justify-between gap-3 text-label">
                    <span className="text-muted">Latency</span>
                    <span className="tabular-nums">{formatLatency(host.rtt_ms)}</span>
                  </div>
                  <div className="flex justify-between gap-3 text-label">
                    <span className="text-muted">Loss</span>
                    <span className="tabular-nums">{formatPercent(host.loss_percent)}</span>
                  </div>
                  <div className="flex justify-between gap-3 text-label">
                    <span className="text-muted">Status duration</span>
                    <span className="tabular-nums">
                      {at === null ? '-' : formatStopwatch(duration(host, at))}
                    </span>
                  </div>
                </li>
              ))}
            </ul>
          </>
        ) : null}
      </main>
    </div>
  )
}
