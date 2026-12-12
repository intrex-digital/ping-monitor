import { useEffect, useMemo, useRef, useState } from 'react'

import { AppLayout } from '@/app/AppLayout'
import { Button, Dialog } from '@/components'
import { HostDetailPage } from '@/features/hosts/HostDetailPage'
import { HostFormDialog } from '@/features/hosts/HostFormDialog'
import {
  useDeleteHost,
  useHosts,
  useResetAllStats,
  useResetHostStats,
} from '@/features/hosts/useHosts'
import { ImportPage } from '@/features/import/ImportPage'
import { useLiveStatus } from '@/features/live/useLiveStatus'
import { HostGrid } from '@/features/monitoring/HostGrid'
import { MonitorToolbar } from '@/features/monitoring/MonitorToolbar'
import { buildMonitorRows } from '@/features/monitoring/rows'
import { SettingsPage } from '@/features/settings/SettingsPage'
import { useSettings } from '@/features/settings/useSettings'
import { ToolsPage } from '@/features/tools/ToolsPage'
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
  const [editing, setEditing] = useState<Host | null>(null)
  const [importOpen, setImportOpen] = useState(false)
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [toolsOpen, setToolsOpen] = useState(false)
  const [detail, setDetail] = useState<Host | null>(null)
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

  function openAdd() {
    setEditing(null)
    setFormOpen(true)
  }

  return (
    <AppLayout
      title="Dashboard"
      onSettings={() => setSettingsOpen(true)}
      onTools={() => setToolsOpen(true)}
    >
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
          onAdd={openAdd}
          onImport={() => setImportOpen(true)}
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
              <Button onClick={openAdd}>Add host</Button>
              <Button variant="secondary" onClick={() => setImportOpen(true)}>
                Import
              </Button>
            </div>
          </div>
        ) : null}

        {visible.length > 0 ? (
          <HostGrid
            rows={visible}
            snapshotAt={snapshot?.at ?? null}
            onOpen={setDetail}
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
      </div>

      {formOpen ? (
        <HostFormDialog
          key={editing?.id ?? 'new'}
          host={editing}
          onClose={() => setFormOpen(false)}
        />
      ) : null}

      <Dialog
        open={importOpen}
        title="Import hosts"
        size="xl"
        onClose={() => setImportOpen(false)}
        footer={
          <Button variant="secondary" onClick={() => setImportOpen(false)}>
            Close
          </Button>
        }
      >
        <ImportPage />
      </Dialog>

      <Dialog
        open={settingsOpen}
        title="Settings"
        size="lg"
        onClose={() => setSettingsOpen(false)}
        footer={
          <Button variant="secondary" onClick={() => setSettingsOpen(false)}>
            Close
          </Button>
        }
      >
        <SettingsPage />
      </Dialog>

      <Dialog
        open={toolsOpen}
        title="Network tools"
        size="lg"
        onClose={() => setToolsOpen(false)}
        footer={
          <Button variant="secondary" onClick={() => setToolsOpen(false)}>
            Close
          </Button>
        }
      >
        <ToolsPage />
      </Dialog>

      <Dialog
        open={detail !== null}
        title={detail?.name ?? 'Host'}
        size="xl"
        onClose={() => setDetail(null)}
        footer={
          <Button variant="secondary" onClick={() => setDetail(null)}>
            Close
          </Button>
        }
      >
        {detail !== null ? <HostDetailPage hostId={detail.id} /> : null}
      </Dialog>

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
