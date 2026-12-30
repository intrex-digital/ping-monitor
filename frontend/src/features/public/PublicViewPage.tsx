import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import { PublicTopBar } from '@/app/TopBar'
import { Button } from '@/components'
import { SiteGroupDiagram } from '@/features/inventory/SiteGroupDiagram'
import { fetchPublicStatus } from '@/services/publicStatus'
import { formatClock } from '@/utils/format'

/** A read-only page anyone on the network can open, with no navigation into the console. */
export function PublicViewPage() {
  const [selectedSiteId, setSelectedSiteId] = useState('')
  const status = useQuery({
    queryKey: ['public-status'],
    queryFn: fetchPublicStatus,
    refetchInterval: 5000,
    retry: 1,
  })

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
                latency_ms: target.latency_ms,
              }))}
              memberships={status.data.memberships ?? []}
              selectedSiteId={selectedSiteId}
              onSiteChange={setSelectedSiteId}
              targetsLoading={false}
              emptySitesMessage="No sites have been configured for public monitoring."
            />
          </div>
        ) : null}
      </main>
    </div>
  )
}
