import { useMemo, useState } from 'react'
import { Download, Pencil, Plus, Trash2, Wrench } from 'lucide-react'
import { Link } from 'react-router-dom'

import { AppLayout } from '@/app/AppLayout'
import { Badge, Button, Card, Dialog } from '@/components'
import { TargetDetailPanel } from '@/features/targets/TargetDetailPanel'
import { TargetFormDialog } from '@/features/targets/TargetFormDialog'
import { useDeleteTarget, useTargets } from '@/features/targets/useTargets'
import { downloadTargetExport } from '@/services/inventory'
import type { StatisticsRange } from '@/types/monitoring'
import type { Target, TargetSummary } from '@/types/target'

function stateWord(target: TargetSummary): string {
  if (!target.enabled) return 'Paused'
  if (target.state === null) return 'Unknown'
  return target.state.health_state.charAt(0).toUpperCase() + target.state.health_state.slice(1)
}

function stateTone(target: TargetSummary): 'up' | 'down' | 'warning' | 'paused' | 'neutral' {
  if (!target.enabled) return 'paused'
  const state = target.state?.health_state
  if (state === 'down') return 'down'
  if (state === 'degraded') return 'warning'
  return state === 'up' ? 'up' : 'neutral'
}

export function TargetsPage() {
  const targets = useTargets()
  const deleteTarget = useDeleteTarget()
  const [search, setSearch] = useState('')
  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Target | null>(null)
  const [detail, setDetail] = useState<TargetSummary | null>(null)
  const [range, setRange] = useState<StatisticsRange>('24h')
  const [removing, setRemoving] = useState<TargetSummary | null>(null)

  function exportTargets() {
    void downloadTargetExport()
      .then((blob) => {
        const url = URL.createObjectURL(blob)
        const link = document.createElement('a')
        link.href = url
        link.download = 'pingmonitor-targets.pdf'
        link.click()
        URL.revokeObjectURL(url)
      })
      .catch(() => undefined)
  }

  const visible = useMemo(() => {
    const term = search.trim().toLowerCase()
    const rows = (targets.data ?? []).filter((target) => target.show_in_target_list)
    if (!term) return rows
    return rows.filter((target) =>
      [target.name, target.host_or_ip, target.site ?? ''].join(' ').toLowerCase().includes(term),
    )
  }, [targets.data, search])

  return (
    <AppLayout>
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-section-title">Targets</h1>
            <p className="text-label text-muted">
              Manage probe targets. Add Console devices here when you want them tracked as targets.
            </p>
          </div>
          <Button variant="secondary" onClick={exportTargets}>
            <Download aria-hidden="true" className="size-4" />
            Export PDF
          </Button>
          <Button
            onClick={() => {
              setEditing(null)
              setFormOpen(true)
            }}
          >
            <Plus aria-hidden="true" className="size-[18px]" />
            Add target
          </Button>
        </div>

        <input
          type="search"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
          placeholder="Search targets"
          aria-label="Search targets"
          className="h-9 w-full max-w-sm rounded-control border border-control-border bg-surface px-3 text-body"
        />

        {targets.isPending ? <p className="text-body text-muted">Loading targets...</p> : null}
        {targets.isError ? (
          <Card>
            <p className="text-body text-status-down">Could not load targets.</p>
            <Button variant="secondary" className="mt-2" onClick={() => void targets.refetch()}>
              Retry
            </Button>
          </Card>
        ) : null}

        {targets.isSuccess && visible.length === 0 ? (
          <Card>
            <p className="text-body">No targets yet.</p>
          </Card>
        ) : null}

        {visible.length > 0 ? (
          <div className="overflow-x-auto rounded-card border border-grid-border bg-surface">
            <table className="w-full min-w-[900px] border-collapse text-body">
              <thead>
                <tr className="bg-grid-header text-grid-header-text">
                  {[
                    '#',
                    'Description',
                    'Host',
                    'Protocol',
                    'Interval',
                    'State',
                    'Loss 10m',
                    'Alerts',
                    'Actions',
                  ].map((heading) => (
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
                {visible.map((target, index) => (
                  <tr
                    key={target.id}
                    className="h-10 border-b border-grid-border last:border-b-0 even:bg-grid-stripe"
                  >
                    <td className="px-2.5 text-label text-muted">{index + 1}</td>
                    <td className="px-2.5">
                      <button
                        type="button"
                        className="text-left hover:underline"
                        onClick={() => setDetail(target)}
                      >
                        {target.name}
                      </button>
                    </td>
                    <td className="px-2.5 font-mono">{target.host_or_ip}</td>
                    <td className="px-2.5">
                      {target.protocol.toUpperCase()}
                      {target.port === null ? '' : `:${String(target.port)}`}
                    </td>
                    <td className="px-2.5 tabular-nums">
                      {(target.interval_ms / 1000).toFixed(1)} s
                    </td>
                    <td className="px-2.5">
                      <Badge tone={stateTone(target)}>{stateWord(target)}</Badge>
                    </td>
                    <td className="px-2.5 tabular-nums">
                      {target.loss_10m === null ? '-' : `${target.loss_10m.toFixed(1)} %`}
                    </td>
                    <td className="px-2.5">
                      {target.firing_incidents === 0 ? (
                        '-'
                      ) : (
                        <Badge tone={target.highest_severity === 'critical' ? 'down' : 'warning'}>
                          {target.firing_incidents} firing
                        </Badge>
                      )}
                    </td>
                    <td className="px-2.5">
                      <div className="flex items-center justify-end gap-1">
                        <button
                          type="button"
                          className="rounded px-1.5 py-1 text-label text-muted hover:bg-background"
                          onClick={() => {
                            setEditing(target)
                            setFormOpen(true)
                          }}
                          aria-label={`Edit ${target.name}`}
                        >
                          <Pencil aria-hidden="true" className="size-3.5" />
                        </button>
                        <Link
                          to={`/tools?tool=${target.protocol === 'icmp' ? 'ping' : 'port_scan'}&target=${encodeURIComponent(target.host_or_ip)}${target.protocol === 'tcp' && target.port ? `&ports=${target.port}` : ''}`}
                          className="rounded px-1.5 py-1 text-label text-muted hover:bg-background"
                          aria-label={`Run diagnostics for ${target.name}`}
                          title="Run diagnostics"
                        >
                          <Wrench aria-hidden="true" className="size-3.5" />
                        </Link>
                        <button
                          type="button"
                          className="rounded px-1.5 py-1 text-label text-muted hover:bg-background"
                          onClick={() => setRemoving(target)}
                          aria-label={`Delete ${target.name}`}
                        >
                          <Trash2 aria-hidden="true" className="size-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>

      {formOpen ? (
        <TargetFormDialog
          key={editing?.id ?? 'new'}
          target={editing}
          onClose={() => setFormOpen(false)}
        />
      ) : null}

      <Dialog
        open={detail !== null}
        title={detail?.name ?? 'Target'}
        size="xl"
        onClose={() => setDetail(null)}
        footer={
          <Button variant="secondary" onClick={() => setDetail(null)}>
            Close
          </Button>
        }
      >
        {detail !== null ? (
          <TargetDetailPanel target={detail} range={range} onRange={setRange} />
        ) : null}
      </Dialog>

      <Dialog
        open={removing !== null}
        title="Delete target"
        onClose={() => setRemoving(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setRemoving(null)}>
              Cancel
            </Button>
            <Button
              variant="destructive"
              isLoading={deleteTarget.isPending}
              onClick={async () => {
                if (removing !== null) {
                  await deleteTarget.mutateAsync(removing.id)
                }
                setRemoving(null)
              }}
            >
              Delete target
            </Button>
          </>
        }
      >
        <p className="text-body">
          Delete {removing?.name}? Its samples, rollups and incidents go too.
        </p>
      </Dialog>
    </AppLayout>
  )
}
