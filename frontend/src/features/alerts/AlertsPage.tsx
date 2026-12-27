import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { AppLayout } from '@/app/AppLayout'
import { Badge, Button, Card } from '@/components'
import { AlertManagement } from '@/features/alerts/AlertManagement'
import { useIncidents } from '@/features/alerts/useAlerts'
import { acknowledgeIncident } from '@/services/alerts'
import type { IncidentState, Severity } from '@/types/alert'
import { formatShortTime, formatStopwatch } from '@/utils/format'

const SELECT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body text-ink'

export function AlertsPage() {
  const [tab, setTab] = useState<'incidents' | 'management'>('incidents')
  const [state, setState] = useState<IncidentState | 'all'>('firing')
  const [severity, setSeverity] = useState<Severity | 'all'>('all')
  const incidents = useIncidents({
    state: state === 'all' ? undefined : state,
    severity: severity === 'all' ? undefined : severity,
    limit: 300,
  })
  const queryClient = useQueryClient()
  const acknowledge = useMutation({
    mutationFn: acknowledgeIncident,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['incidents'] }),
  })

  const firing = incidents.data?.filter((incident) => incident.state === 'firing').length ?? 0

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-section-title">Alerts</h1>
            <p className="text-label text-muted">
              {tab === 'incidents'
                ? `${firing} firing incident${firing === 1 ? '' : 's'} in the current view.`
                : 'Configure alert rules, maintenance windows, dependencies, and monitor health.'}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              variant={tab === 'incidents' ? 'primary' : 'secondary'}
              onClick={() => setTab('incidents')}
            >
              Incidents
            </Button>
            <Button
              variant={tab === 'management' ? 'primary' : 'secondary'}
              onClick={() => setTab('management')}
            >
              Manage alerts
            </Button>
            {tab === 'incidents' ? (
              <>
                <label className="flex items-center gap-1 text-label">
                  State
                  <select
                    className={SELECT}
                    value={state}
                    onChange={(event) => setState(event.target.value as IncidentState | 'all')}
                  >
                    <option value="firing">Firing</option>
                    <option value="resolved">Resolved</option>
                    <option value="all">All</option>
                  </select>
                </label>
                <label className="flex items-center gap-1 text-label">
                  Severity
                  <select
                    className={SELECT}
                    value={severity}
                    onChange={(event) => setSeverity(event.target.value as Severity | 'all')}
                  >
                    <option value="all">All</option>
                    <option value="critical">Critical</option>
                    <option value="warning">Warning</option>
                  </select>
                </label>
                <Button variant="secondary" onClick={() => void incidents.refetch()}>
                  Refresh
                </Button>
              </>
            ) : null}
          </div>
        </div>

        {tab === 'management' ? <AlertManagement /> : null}
        {tab === 'incidents' ? (
          <>
            {incidents.isPending ? (
              <p className="text-body text-muted">Loading incidents...</p>
            ) : null}
            {incidents.isError ? (
              <Card>
                <p className="text-body text-status-down">Could not load incidents.</p>
                <Button
                  variant="secondary"
                  className="mt-2"
                  onClick={() => void incidents.refetch()}
                >
                  Retry
                </Button>
              </Card>
            ) : null}
            {incidents.isSuccess && incidents.data.length === 0 ? (
              <Card>
                <p className="text-body text-muted">No incidents match this filter.</p>
              </Card>
            ) : null}

            {incidents.isSuccess && incidents.data.length > 0 ? (
              <div className="overflow-x-auto rounded-card border border-grid-border bg-surface">
                <table className="w-full min-w-[980px] border-collapse text-body">
                  <thead>
                    <tr className="bg-grid-header text-grid-header-text">
                      {[
                        'Target',
                        'Rule',
                        'Severity',
                        'State',
                        'Opened',
                        'Resolved',
                        'Duration',
                        'Peak',
                        'Samples',
                        'Suppression',
                        'Action',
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
                    {incidents.data.map((incident) => (
                      <tr
                        key={incident.id}
                        className="h-10 border-b border-grid-border last:border-b-0 even:bg-grid-stripe"
                      >
                        <td className="px-2.5">
                          <p>{incident.target_name}</p>
                          <p className="font-mono text-label text-muted">{incident.target_host}</p>
                        </td>
                        <td className="px-2.5">{incident.rule_name}</td>
                        <td className="px-2.5">
                          <Badge tone={incident.severity === 'critical' ? 'down' : 'warning'}>
                            {incident.severity}
                          </Badge>
                        </td>
                        <td className="px-2.5">
                          <Badge tone={incident.state === 'firing' ? 'down' : 'up'}>
                            {incident.state}
                          </Badge>
                        </td>
                        <td className="px-2.5 tabular-nums">
                          {formatShortTime(incident.opened_at)}
                        </td>
                        <td className="px-2.5 tabular-nums">
                          {incident.resolved_at === null
                            ? '-'
                            : formatShortTime(incident.resolved_at)}
                        </td>
                        <td className="px-2.5 tabular-nums">
                          {incident.resolved_at === null
                            ? 'ongoing'
                            : formatStopwatch(
                                (Date.parse(incident.resolved_at) -
                                  Date.parse(incident.opened_at)) /
                                  1000,
                              )}
                        </td>
                        <td className="px-2.5 tabular-nums">
                          {incident.peak_value === null ? '-' : incident.peak_value.toFixed(1)}
                        </td>
                        <td className="px-2.5 tabular-nums">{incident.sample_count}</td>
                        <td className="px-2.5">
                          {incident.suppressed ? (
                            <Badge tone="neutral">
                              {incident.suppressed_by === null
                                ? 'maintenance'
                                : `by #${String(incident.suppressed_by)}`}
                            </Badge>
                          ) : (
                            '-'
                          )}
                        </td>
                        <td className="px-2.5">
                          {incident.state === 'firing' && incident.acknowledged_at === null ? (
                            <Button
                              variant="secondary"
                              disabled={acknowledge.isPending}
                              onClick={() => acknowledge.mutate(incident.id)}
                            >
                              Acknowledge
                            </Button>
                          ) : incident.acknowledged_at !== null ? (
                            <span className="text-label text-muted">
                              {incident.acknowledged_by ?? 'acknowledged'}
                            </span>
                          ) : (
                            '-'
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </>
        ) : null}
      </div>
    </AppLayout>
  )
}
