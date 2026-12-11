import { useMemo, useState } from 'react'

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

export function HostsPage() {
  const hosts = useHosts()
  const settings = useSettings()
  const { snapshot } = useLiveStatus()
  const deleteHost = useDeleteHost()
  const resetHost = useResetHostStats()
  const resetAll = useResetAllStats()

  const [search, setSearch] = useState('')
  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Host | null>(null)
  const [removing, setRemoving] = useState<Host | null>(null)
  const [resetting, setResetting] = useState<Host | null>(null)
  const [confirmResetAll, setConfirmResetAll] = useState(false)

  const rows = useMemo(
    () =>
      buildMonitorRows({
        hosts: hosts.data ?? [],
        statuses: snapshot?.hosts ?? [],
        at: snapshot?.at ?? null,
        warningLatencyMs: settings.data?.warning_latency_ms ?? 150,
        warningLossPercent: settings.data?.warning_loss_percent ?? 2,
      }),
    [hosts.data, snapshot, settings.data],
  )

  const visible = useMemo(() => {
    const term = search.trim().toLowerCase()
    if (!term) {
      return rows
    }
    return rows.filter((row) =>
      [row.host.name, row.host.address, row.host.group_name ?? '', row.host.notes ?? '']
        .join(' ')
        .toLowerCase()
        .includes(term),
    )
  }, [rows, search])

  function openAdd() {
    setEditing(null)
    setFormOpen(true)
  }

  return (
    <div className="flex flex-col gap-3">
      <MonitorToolbar
        search={search}
        onSearch={setSearch}
        onAdd={openAdd}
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
          <Button className="mt-3" onClick={openAdd}>
            Add host
          </Button>
        </div>
      ) : null}

      {visible.length > 0 ? (
        <HostGrid
          rows={visible}
          snapshotAt={snapshot?.at ?? null}
          onEdit={(host) => {
            setEditing(host)
            setFormOpen(true)
          }}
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

      {formOpen ? (
        <HostFormDialog
          key={editing?.id ?? 'new'}
          host={editing}
          onClose={() => setFormOpen(false)}
        />
      ) : null}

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
    </div>
  )
}
