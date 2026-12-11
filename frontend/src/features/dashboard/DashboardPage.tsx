import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { AppLayout } from '@/app/AppLayout'
import { Button, Dialog } from '@/components'
import { HostFormDialog } from '@/features/hosts/HostFormDialog'
import {
  useDeleteHost,
  useHosts,
  useResetAllStats,
  useResetHostStats,
} from '@/features/hosts/useHosts'
import { useLiveStatus } from '@/features/live/useLiveStatus'
import { HostGrid } from '@/features/monitoring/HostGrid'
import { MonitorToolbar } from '@/features/monitoring/MonitorToolbar'
import { buildMonitorRows } from '@/features/monitoring/rows'
import { useSettings } from '@/features/settings/useSettings'
import type { Host } from '@/types/host'
import { formatShortTime } from '@/utils/format'

export function DashboardPage() {
  const hosts = useHosts()
  const settings = useSettings()
  const { snapshot, isConnected } = useLiveStatus()
  const deleteHost = useDeleteHost()
  const resetHost = useResetHostStats()
  const resetAll = useResetAllStats()

  const [search, setSearch] = useState('')
  const [formOpen, setFormOpen] = useState(false)
  const [removing, setRemoving] = useState<Host | null>(null)
  const [resetting, setResetting] = useState<Host | null>(null)
  const [confirmResetAll, setConfirmResetAll] = useState(false)

  const warningMs = settings.data?.warning_latency_ms ?? 150
  const warningLoss = settings.data?.warning_loss_percent ?? 2

  const rows = useMemo(
    () =>
      buildMonitorRows({
        hosts: hosts.data ?? [],
        statuses: snapshot?.hosts ?? [],
        at: snapshot?.at ?? null,
        warningLatencyMs: warningMs,
        warningLossPercent: warningLoss,
      }),
    [hosts.data, snapshot, warningMs, warningLoss],
  )

  const visible = useMemo(() => {
    const term = search.trim().toLowerCase()
    if (!term) {
      return rows
    }
    return rows.filter((row) =>
      [row.host.name, row.host.address, row.host.group_name ?? '']
        .join(' ')
        .toLowerCase()
        .includes(term),
    )
  }, [rows, search])

  // Screen readers hear state changes, not every counter refresh. Writing the text straight into the
  // live region avoids a second render for something only a screen reader reads.
  const previousStates = useRef(new Map<number, string>())
  const announcementRef = useRef<HTMLParagraphElement>(null)

  useEffect(() => {
    const changes: string[] = []
    for (const row of rows) {
      const previous = previousStates.current.get(row.host.id)
      if (previous !== undefined && previous !== row.state) {
        if (row.state === 'down') changes.push(`${row.host.name} is down`)
        if (row.state === 'up' && previous === 'down') changes.push(`${row.host.name} is up`)
      }
    }
    previousStates.current = new Map(rows.map((row) => [row.host.id, row.state]))
    if (changes.length > 0 && announcementRef.current !== null) {
      announcementRef.current.textContent = changes.join('. ')
    }
  }, [rows])

  return (
    <AppLayout title="Dashboard">
      <div className="flex flex-col gap-3">
        <p ref={announcementRef} className="sr-only" role="status" aria-live="polite" />

        {!isConnected && snapshot !== null ? (
          <p className="rounded-card border border-status-warning bg-status-warning-bg px-3 py-2 text-body text-status-warning">
            Connection lost. Showing data from {formatShortTime(snapshot.at)}.
          </p>
        ) : null}

        <MonitorToolbar
          search={search}
          onSearch={setSearch}
          onAdd={() => setFormOpen(true)}
          onResetAll={() => setConfirmResetAll(true)}
          resettingAll={resetAll.isPending}
        />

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
          <div className="rounded-card border border-border bg-surface p-6">
            <p className="text-body">No hosts yet. Add one, or import a list.</p>
            <div className="mt-3 flex gap-2">
              <Button onClick={() => setFormOpen(true)}>Add host</Button>
              <Link
                to="/hosts/import"
                className="inline-flex h-9 items-center rounded-control border border-control-border px-3 text-body text-ink hover:bg-background"
              >
                Import
              </Link>
            </div>
          </div>
        ) : null}

        {visible.length > 0 ? (
          <HostGrid
            rows={visible}
            snapshotAt={snapshot?.at ?? null}
            onDelete={setRemoving}
            onReset={setResetting}
            resettingHostId={resetHost.isPending ? resetHost.variables : null}
          />
        ) : null}

        {hosts.isSuccess && hosts.data.length > 0 && visible.length === 0 ? (
          <div className="rounded-card border border-border bg-surface p-6">
            <p className="text-body">No hosts match “{search}”.</p>
            <Button variant="secondary" className="mt-3" onClick={() => setSearch('')}>
              Clear search
            </Button>
          </div>
        ) : null}
      </div>

      {formOpen ? <HostFormDialog host={null} onClose={() => setFormOpen(false)} /> : null}

      <Dialog
        open={removing !== null}
        title="Delete host"
        onClose={() => setRemoving(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setRemoving(null)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              isLoading={deleteHost.isPending}
              onClick={async () => {
                if (removing !== null) {
                  await deleteHost.mutateAsync(removing.id)
                }
                setRemoving(null)
              }}
            >
              Delete host
            </Button>
          </>
        }
      >
        <p className="text-body">
          Delete {removing?.name} ({removing?.address})? Its results and up/down history go too.
        </p>
      </Dialog>

      <Dialog
        open={resetting !== null}
        title="Reset ping statistics"
        onClose={() => setResetting(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setResetting(null)}>
              Cancel
            </Button>
            <Button
              isLoading={resetHost.isPending}
              onClick={async () => {
                if (resetting !== null) {
                  await resetHost.mutateAsync(resetting.id)
                }
                setResetting(null)
              }}
            >
              Reset statistics
            </Button>
          </>
        }
      >
        <p className="text-body">
          Reset the counters and stored results for {resetting?.name}? The host and its outage log
          stay.
        </p>
      </Dialog>

      <Dialog
        open={confirmResetAll}
        title="Reset all ping statistics"
        onClose={() => setConfirmResetAll(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setConfirmResetAll(false)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              isLoading={resetAll.isPending}
              onClick={async () => {
                await resetAll.mutateAsync()
                setConfirmResetAll(false)
              }}
            >
              Reset everything
            </Button>
          </>
        }
      >
        <p className="text-body">
          Clear the counters and stored results for every host? Hosts and the outage log stay.
        </p>
      </Dialog>
    </AppLayout>
  )
}
