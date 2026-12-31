import type { FormEvent } from 'react'
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { AppLayout } from '@/app/AppLayout'
import { Button, Card, QueryErrors } from '@/components'
import { useTargets } from '@/features/targets/useTargets'
import { fetchGroups, fetchSites } from '@/services/inventory'
import {
  createReportSchedule,
  createSlaReport,
  deleteReportSchedule,
  exportSlaReport,
  fetchReportSchedules,
  updateReportSchedule,
} from '@/services/reports'
import type { ReportScope, ReportScheduleInput, SlaQuery } from '@/services/reports'

const INPUT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body'

function localDateTime(date: Date) {
  const pad = (value: number) => String(value).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function saveDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

export function ReportsPage() {
  const queryClient = useQueryClient()
  const targets = useTargets()
  const groups = useQuery({ queryKey: ['inventory-groups'], queryFn: fetchGroups })
  const sites = useQuery({ queryKey: ['inventory-sites'], queryFn: fetchSites })
  const schedules = useQuery({ queryKey: ['report-schedules'], queryFn: fetchReportSchedules })
  const [scopeType, setScopeType] = useState<ReportScope>('all')
  const [scopeId, setScopeId] = useState('')
  const [startAt, setStartAt] = useState(() => localDateTime(new Date(Date.now() - 86_400_000)))
  const [endAt, setEndAt] = useState(() => localDateTime(new Date()))
  const [slaTarget, setSlaTarget] = useState('99.9')
  const [scheduleName, setScheduleName] = useState('')
  const [cadence, setCadence] = useState<ReportScheduleInput['cadence']>('daily')
  const [period, setPeriod] = useState<ReportScheduleInput['period']>('30d')
  const [deliveryTime, setDeliveryTime] = useState('08:00')
  const [channels, setChannels] = useState<ReportScheduleInput['channels']>(['email', 'chat'])
  const [error, setError] = useState<string | null>(null)
  const [view, setView] = useState<'build' | 'scheduled'>('build')

  const startDate = new Date(startAt)
  const endDate = new Date(endAt)
  const validDates =
    Number.isFinite(startDate.getTime()) &&
    Number.isFinite(endDate.getTime()) &&
    endDate > startDate
  const validSlaTarget = Number(slaTarget) > 0 && Number(slaTarget) <= 100
  const query: SlaQuery = {
    scope_type: scopeType,
    scope_id: scopeType === 'all' ? null : Number(scopeId),
    start_at: validDates ? startDate.toISOString() : '',
    end_at: validDates ? endDate.toISOString() : '',
    sla_target_pct: Number(slaTarget),
  }
  const report = useMutation({
    mutationFn: createSlaReport,
    onError: (cause: Error) => setError(cause.message),
  })
  const scheduleMutation = useMutation({
    mutationFn: createReportSchedule,
    onSuccess: () => {
      setError(null)
      setScheduleName('')
      void queryClient.invalidateQueries({ queryKey: ['report-schedules'] })
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const updateMutation = useMutation({
    mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) =>
      updateReportSchedule(id, enabled),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['report-schedules'] }),
    onError: (cause: Error) => setError(cause.message),
  })
  const deleteMutation = useMutation({
    mutationFn: deleteReportSchedule,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['report-schedules'] }),
    onError: (cause: Error) => setError(cause.message),
  })
  const scopeOptions =
    scopeType === 'group'
      ? (groups.data ?? []).map((row) => ({ id: row.id, name: row.name }))
      : scopeType === 'site'
        ? (sites.data ?? []).map((row) => ({ id: row.id, name: row.name }))
        : (targets.data ?? []).map((row) => ({ id: row.id, name: row.name }))
  const activeScopeValid = scopeType === 'all' || (scopeId !== '' && Number(scopeId) > 0)

  async function exportPdfReport() {
    try {
      setError(null)
      const blob = await exportSlaReport(query, 'pdf')
      saveDownload(blob, 'pingmonitor-sla.pdf')
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Report export failed.')
    }
  }

  function createSchedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (channels.length === 0) {
      setError('Choose at least one delivery channel.')
      return
    }
    const schedule: ReportScheduleInput = {
      name: scheduleName,
      cadence,
      period,
      scope_type: scopeType,
      scope_id: scopeType === 'all' ? null : Number(scopeId),
      sla_target_pct: Number(slaTarget),
      channels,
      timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
      delivery_time: deliveryTime,
      weekday: cadence === 'weekly' ? 1 : null,
      day_of_month: cadence === 'monthly' ? 1 : null,
      enabled: true,
    }
    scheduleMutation.mutate(schedule)
  }

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-section-title">SLA reports</h1>
          <p className="text-label text-muted">
            Availability uses probe rollups and excludes overlapping planned maintenance.
          </p>
        </div>
        <QueryErrors
          items={[
            {
              resource: 'targets',
              isError: targets.isError,
              error: targets.error,
              onRetry: () => void targets.refetch(),
            },
            {
              resource: 'groups',
              isError: groups.isError,
              error: groups.error,
              onRetry: () => void groups.refetch(),
            },
            {
              resource: 'sites',
              isError: sites.isError,
              error: sites.error,
              onRetry: () => void sites.refetch(),
            },
            {
              resource: 'report schedules',
              isError: schedules.isError,
              error: schedules.error,
              onRetry: () => void schedules.refetch(),
            },
          ]}
        />
        {error ? (
          <p role="alert" className="text-body text-status-down">
            {error}
          </p>
        ) : null}

        <div className="flex gap-2" role="tablist" aria-label="SLA report pages">
          <Button
            role="tab"
            aria-selected={view === 'build'}
            variant={view === 'build' ? 'primary' : 'secondary'}
            onClick={() => setView('build')}
          >
            Build report
          </Button>
          <Button
            role="tab"
            aria-selected={view === 'scheduled'}
            variant={view === 'scheduled' ? 'primary' : 'secondary'}
            onClick={() => setView('scheduled')}
          >
            Scheduled delivery
          </Button>
        </div>

        {view === 'build' ? (
          <Card>
            <h2 className="mb-3 text-subsection-title">Build report</h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              <label className="flex flex-col gap-1 text-label">
                Scope
                <select
                  className={INPUT}
                  value={scopeType}
                  onChange={(event) => {
                    setScopeType(event.target.value as ReportScope)
                    setScopeId('')
                  }}
                >
                  <option value="all">All targets</option>
                  <option value="group">Device group</option>
                  <option value="site">Site</option>
                  <option value="target">Target</option>
                </select>
              </label>
              {scopeType !== 'all' ? (
                <label className="flex flex-col gap-1 text-label">
                  Select {scopeType}
                  <select
                    className={INPUT}
                    value={scopeId}
                    onChange={(event) => setScopeId(event.target.value)}
                  >
                    <option value="">Choose {scopeType}</option>
                    {scopeOptions.map((option) => (
                      <option key={option.id} value={option.id}>
                        {option.name}
                      </option>
                    ))}
                  </select>
                </label>
              ) : null}
              <label className="flex flex-col gap-1 text-label">
                Start
                <input
                  className={INPUT}
                  type="datetime-local"
                  value={startAt}
                  onChange={(event) => setStartAt(event.target.value)}
                />
              </label>
              <label className="flex flex-col gap-1 text-label">
                End
                <input
                  className={INPUT}
                  type="datetime-local"
                  value={endAt}
                  onChange={(event) => setEndAt(event.target.value)}
                />
              </label>
              <label className="flex flex-col gap-1 text-label">
                SLA target (%)
                <input
                  className={INPUT}
                  type="number"
                  min="0.001"
                  max="100"
                  step="0.001"
                  value={slaTarget}
                  onChange={(event) => setSlaTarget(event.target.value)}
                />
              </label>
            </div>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button
                disabled={!activeScopeValid || !validDates || !validSlaTarget || report.isPending}
                onClick={() => {
                  setError(null)
                  report.mutate(query)
                }}
              >
                {report.isPending ? 'Calculating…' : 'Generate report'}
              </Button>
              <Button
                variant="secondary"
                disabled={!activeScopeValid || !validDates || !validSlaTarget}
                onClick={() => void exportPdfReport()}
              >
                Download PDF
              </Button>
            </div>
          </Card>
        ) : null}

        {view === 'build' && report.data ? (
          <Card className="overflow-x-auto">
            <h2 className="text-subsection-title">{report.data.scope_name}</h2>
            <p className="mb-3 text-label text-muted">
              Availability:{' '}
              {report.data.availability_pct === null
                ? 'No data'
                : `${report.data.availability_pct.toFixed(4)}%`}
              {' · '}SLA{' '}
              {report.data.meets_sla === null
                ? 'not evaluated'
                : report.data.meets_sla
                  ? 'met'
                  : 'missed'}
              {' · '}Maintenance excluded: {report.data.excluded_seconds.toFixed(0)} seconds
              {' · '}Incidents: {report.data.incident_count}
            </p>
            <table className="w-full min-w-[700px] text-body">
              <thead>
                <tr className="border-b border-border text-left text-label text-muted">
                  <th className="p-2">Target</th>
                  <th className="p-2">Site / groups</th>
                  <th className="p-2">Availability</th>
                  <th className="p-2">Excluded probes</th>
                  <th className="p-2">Downtime</th>
                  <th className="p-2">Incidents</th>
                </tr>
              </thead>
              <tbody>
                {report.data.targets.map((row) => (
                  <tr key={row.target_id} className="border-b border-border last:border-0">
                    <td className="p-2">
                      {row.target_name}
                      <span className="ml-2 text-label text-muted">{row.host_or_ip}</span>
                    </td>
                    <td className="p-2">
                      {[row.site, ...row.groups].filter(Boolean).join(' · ') || '—'}
                    </td>
                    <td className="p-2">
                      {row.availability_pct === null
                        ? 'No data'
                        : `${row.availability_pct.toFixed(4)}%`}
                    </td>
                    <td className="p-2">{row.excluded_count.toFixed(1)}</td>
                    <td className="p-2">{row.estimated_downtime_seconds.toFixed(1)} s</td>
                    <td className="p-2">
                      {row.incident_count} ({row.critical_incident_count} critical)
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        ) : null}

        {view === 'scheduled' ? (
          <Card>
            <h2 className="mb-3 text-subsection-title">Scheduled delivery</h2>
            <form className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4" onSubmit={createSchedule}>
              <input
                className={INPUT}
                value={scheduleName}
                onChange={(event) => setScheduleName(event.target.value)}
                placeholder="Schedule name"
                aria-label="Schedule name"
                required
              />
              <select
                className={INPUT}
                value={cadence}
                onChange={(event) =>
                  setCadence(event.target.value as ReportScheduleInput['cadence'])
                }
              >
                <option value="daily">Daily</option>
                <option value="weekly">Weekly (Monday)</option>
                <option value="monthly">Monthly (1st)</option>
              </select>
              <select
                className={INPUT}
                value={period}
                onChange={(event) => setPeriod(event.target.value as ReportScheduleInput['period'])}
              >
                <option value="24h">Previous 24 hours</option>
                <option value="7d">Previous 7 days</option>
                <option value="30d">Previous 30 days</option>
                <option value="90d">Previous 90 days</option>
                <option value="365d">Previous 365 days</option>
                <option value="calendar_month">Previous calendar month</option>
              </select>
              <input
                className={INPUT}
                type="time"
                value={deliveryTime}
                onChange={(event) => setDeliveryTime(event.target.value)}
                aria-label="Delivery time"
              />
              <fieldset className="flex flex-wrap gap-3 text-label">
                <legend className="sr-only">Delivery channels</legend>
                {(['email', 'chat', 'page'] as const).map((channel) => (
                  <label key={channel} className="flex items-center gap-1">
                    <input
                      type="checkbox"
                      checked={channels.includes(channel)}
                      onChange={(event) =>
                        setChannels((current) =>
                          event.target.checked
                            ? [...current, channel]
                            : current.filter((value) => value !== channel),
                        )
                      }
                    />
                    {channel}
                  </label>
                ))}
              </fieldset>
              <Button
                type="submit"
                disabled={
                  !scheduleName.trim() ||
                  !activeScopeValid ||
                  !validSlaTarget ||
                  scheduleMutation.isPending
                }
              >
                Create schedule
              </Button>
            </form>
            <ul className="mt-3 divide-y divide-border">
              {(schedules.data ?? []).map((schedule) => (
                <li
                  key={schedule.id}
                  className="flex flex-wrap items-center justify-between gap-2 py-2 text-body"
                >
                  <span>
                    {schedule.name} · {schedule.cadence} · {schedule.period} ·{' '}
                    {schedule.channels.join(', ')}
                    <span className="ml-2 text-label text-muted">
                      Next:{' '}
                      {schedule.next_run_at
                        ? new Date(schedule.next_run_at).toLocaleString()
                        : 'disabled'}
                    </span>
                  </span>
                  <span className="flex gap-2">
                    <Button
                      variant="secondary"
                      onClick={() =>
                        updateMutation.mutate({ id: schedule.id, enabled: !schedule.enabled })
                      }
                    >
                      {schedule.enabled ? 'Disable' : 'Enable'}
                    </Button>
                    <Button variant="secondary" onClick={() => deleteMutation.mutate(schedule.id)}>
                      Delete
                    </Button>
                  </span>
                </li>
              ))}
            </ul>
          </Card>
        ) : null}
      </div>
    </AppLayout>
  )
}
