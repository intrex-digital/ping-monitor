import { useState, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { Button, Card, QueryErrors } from '@/components'
import { useTargets } from '@/features/targets/useTargets'
import {
  addTargetDependency,
  copyAlertRule,
  createAlertRule,
  createMaintenanceWindow,
  deleteAlertRule,
  deleteMaintenanceWindow,
  deleteTargetDependency,
  fetchMaintenanceWindows,
  fetchOperationalHealth,
  fetchRules,
  fetchTargetDependencies,
  testAlertRule,
  updateAlertRule,
  updateMaintenanceWindow,
} from '@/services/alerts'
import type { AlertMetric, AlertRuleInput, Severity } from '@/types/alert'
import { formatShortTime } from '@/utils/format'

const INPUT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body text-ink'
const FIELD = 'flex flex-col gap-1 text-label text-muted'

const EMPTY_RULE: AlertRuleInput = {
  name: '',
  metric: 'loss_pct',
  operator: 'gte',
  threshold_value: 20,
  baseline_multiplier: null,
  window_seconds: 60,
  min_samples: 5,
  clear_window_seconds: 60,
  severity: 'warning',
  enabled: true,
  description: null,
}

function message(error: Error | null): string | null {
  return error === null ? null : error.message
}

export function AlertManagement() {
  const client = useQueryClient()
  const targets = useTargets()
  const rules = useQuery({ queryKey: ['alert-rules'], queryFn: fetchRules })
  const maintenance = useQuery({
    queryKey: ['maintenance-windows'],
    queryFn: fetchMaintenanceWindows,
  })
  const operational = useQuery({
    queryKey: ['operational-health'],
    queryFn: fetchOperationalHealth,
    refetchInterval: 10_000,
  })
  const [draft, setDraft] = useState<AlertRuleInput>(EMPTY_RULE)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [testTargetId, setTestTargetId] = useState('')
  const [dependencyTargetId, setDependencyTargetId] = useState('')
  const [upstreamId, setUpstreamId] = useState('')
  const [windowName, setWindowName] = useState('')
  const [windowTargetId, setWindowTargetId] = useState('')
  const [windowSite, setWindowSite] = useState('')
  const [editingWindowId, setEditingWindowId] = useState<number | null>(null)
  const [windowStarts, setWindowStarts] = useState('')
  const [windowEnds, setWindowEnds] = useState('')

  const refreshRules = () => client.invalidateQueries({ queryKey: ['alert-rules'] })
  const saveRule = useMutation({
    mutationFn: () =>
      editingId === null ? createAlertRule(draft) : updateAlertRule(editingId, draft),
    onSuccess: () => {
      setDraft(EMPTY_RULE)
      setEditingId(null)
      void refreshRules()
    },
  })
  const copyRule = useMutation({
    mutationFn: copyAlertRule,
    onSuccess: () => void refreshRules(),
  })
  const removeRule = useMutation({
    mutationFn: deleteAlertRule,
    onSuccess: () => void refreshRules(),
  })
  const toggleRule = useMutation({
    mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) =>
      updateAlertRule(id, { enabled }),
    onSuccess: () => void refreshRules(),
  })
  const testRule = useMutation({
    mutationFn: ({ id, targetId }: { id: number; targetId: number }) => testAlertRule(id, targetId),
  })
  const saveWindow = useMutation({
    mutationFn: (input: Parameters<typeof createMaintenanceWindow>[0]) =>
      editingWindowId === null
        ? createMaintenanceWindow(input)
        : updateMaintenanceWindow(editingWindowId, input),
    onSuccess: () => {
      setWindowName('')
      setWindowStarts('')
      setWindowEnds('')
      setWindowSite('')
      setWindowTargetId('')
      setEditingWindowId(null)
      void client.invalidateQueries({ queryKey: ['maintenance-windows'] })
    },
  })
  const removeWindow = useMutation({
    mutationFn: deleteMaintenanceWindow,
    onSuccess: () => void client.invalidateQueries({ queryKey: ['maintenance-windows'] }),
  })
  const dependencies = useQuery({
    queryKey: ['target-dependencies', dependencyTargetId],
    queryFn: () => fetchTargetDependencies(Number(dependencyTargetId)),
    enabled: dependencyTargetId !== '',
  })
  const addDependency = useMutation({
    mutationFn: () => addTargetDependency(Number(dependencyTargetId), Number(upstreamId)),
    onSuccess: () => {
      setUpstreamId('')
      void client.invalidateQueries({ queryKey: ['target-dependencies', dependencyTargetId] })
    },
  })
  const removeDependency = useMutation({
    mutationFn: ({
      targetId,
      dependsOnTargetId,
    }: {
      targetId: number
      dependsOnTargetId: number
    }) => deleteTargetDependency(targetId, dependsOnTargetId),
    onSuccess: () =>
      void client.invalidateQueries({ queryKey: ['target-dependencies', dependencyTargetId] }),
  })

  function submitRule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    saveRule.mutate()
  }

  function submitWindow(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    saveWindow.mutate({
      name: windowName,
      starts_at: new Date(windowStarts).toISOString(),
      ends_at: new Date(windowEnds).toISOString(),
      target_id: windowTargetId === '' ? null : Number(windowTargetId),
      site: windowTargetId === '' && windowSite.trim() !== '' ? windowSite.trim() : null,
    })
  }

  function editWindow(window: {
    id: number
    name: string
    starts_at: string
    ends_at: string
    target_id: number | null
    site: string | null
  }) {
    const asLocalInput = (value: string) => {
      const date = new Date(value)
      return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
    }
    setEditingWindowId(window.id)
    setWindowName(window.name)
    setWindowStarts(asLocalInput(window.starts_at))
    setWindowEnds(asLocalInput(window.ends_at))
    setWindowTargetId(window.target_id === null ? '' : String(window.target_id))
    setWindowSite(window.site ?? '')
  }

  const selectedDependencyTarget = Number(dependencyTargetId)
  const targetsData = targets.data ?? []
  const probe = operational.data?.probe
  const retention = operational.data?.retention

  return (
    <div className="flex flex-col gap-4">
      <QueryErrors
        items={[
          {
            resource: 'alert rules',
            isError: rules.isError,
            error: rules.error,
            onRetry: () => void rules.refetch(),
          },
          {
            resource: 'targets',
            isError: targets.isError,
            error: targets.error,
            onRetry: () => void targets.refetch(),
          },
          {
            resource: 'maintenance windows',
            isError: maintenance.isError,
            error: maintenance.error,
            onRetry: () => void maintenance.refetch(),
          },
          {
            resource: 'operational health',
            isError: operational.isError,
            error: operational.error,
            onRetry: () => void operational.refetch(),
          },
          {
            resource: 'target dependencies',
            isError: dependencies.isError,
            error: dependencies.error,
            onRetry: () => void dependencies.refetch(),
          },
        ]}
      />
      <Card>
        <h2 className="text-card-title">Alert rules</h2>
        <form className="mt-3 grid gap-3 md:grid-cols-4" onSubmit={submitRule}>
          <label className={FIELD}>
            Rule name
            <input
              className={INPUT}
              required
              value={draft.name}
              onChange={(event) => setDraft({ ...draft, name: event.target.value })}
            />
          </label>
          <label className={FIELD}>
            Metric
            <select
              className={INPUT}
              value={draft.metric}
              onChange={(event) =>
                setDraft({ ...draft, metric: event.target.value as AlertMetric })
              }
            >
              <option value="loss_pct">Packet loss (%)</option>
              <option value="consecutive_timeouts">Consecutive timeouts</option>
              <option value="rtt_p95_us">RTT p95 (µs)</option>
              <option value="jitter_us">Jitter (µs)</option>
              <option value="flap_count_1h">Flaps per hour</option>
            </select>
          </label>
          <label className={FIELD}>
            Operator
            <select
              className={INPUT}
              value={draft.operator}
              onChange={(event) =>
                setDraft({
                  ...draft,
                  operator: event.target.value as AlertRuleInput['operator'],
                })
              }
            >
              <option value="gt">&gt;</option>
              <option value="gte">≥</option>
              <option value="lt">&lt;</option>
              <option value="lte">≤</option>
            </select>
          </label>
          <label className={FIELD}>
            Threshold
            <input
              className={INPUT}
              type="number"
              min="0"
              step="any"
              required
              value={draft.threshold_value}
              onChange={(event) =>
                setDraft({ ...draft, threshold_value: Number(event.target.value) })
              }
            />
          </label>
          <label className={FIELD}>
            Severity
            <select
              className={INPUT}
              value={draft.severity}
              onChange={(event) => setDraft({ ...draft, severity: event.target.value as Severity })}
            >
              <option value="warning">Warning</option>
              <option value="critical">Critical</option>
            </select>
          </label>
          <label className={FIELD}>
            Window (seconds)
            <input
              className={INPUT}
              type="number"
              min="10"
              max="604800"
              value={draft.window_seconds}
              onChange={(event) =>
                setDraft({ ...draft, window_seconds: Number(event.target.value) })
              }
            />
          </label>
          <label className={FIELD}>
            Minimum samples
            <input
              className={INPUT}
              type="number"
              min="1"
              value={draft.min_samples}
              onChange={(event) => setDraft({ ...draft, min_samples: Number(event.target.value) })}
            />
          </label>
          <label className={FIELD}>
            Clear window (seconds)
            <input
              className={INPUT}
              type="number"
              min="10"
              max="604800"
              value={draft.clear_window_seconds}
              onChange={(event) =>
                setDraft({ ...draft, clear_window_seconds: Number(event.target.value) })
              }
            />
          </label>
          <label className={FIELD}>
            Baseline multiplier (optional)
            <input
              className={INPUT}
              type="number"
              min="0.01"
              max="1000"
              step="any"
              value={draft.baseline_multiplier ?? ''}
              onChange={(event) =>
                setDraft({
                  ...draft,
                  baseline_multiplier:
                    event.target.value === '' ? null : Number(event.target.value),
                })
              }
            />
          </label>
          <label className={`${FIELD} md:col-span-3`}>
            Description (optional)
            <input
              className={INPUT}
              maxLength={2000}
              value={draft.description ?? ''}
              onChange={(event) => setDraft({ ...draft, description: event.target.value || null })}
            />
          </label>
          <div className="flex items-end gap-2 md:col-span-4">
            <Button type="submit" disabled={saveRule.isPending}>
              {editingId === null ? 'Create rule' : 'Save rule'}
            </Button>
            {editingId !== null ? (
              <Button
                variant="secondary"
                onClick={() => {
                  setDraft(EMPTY_RULE)
                  setEditingId(null)
                }}
              >
                Cancel edit
              </Button>
            ) : null}
            {toggleRule.error ? (
              <p className="mt-2 text-label text-status-down">{message(toggleRule.error)}</p>
            ) : null}
          </div>
        </form>
        {message(saveRule.error) ? (
          <p className="mt-2 text-label text-status-down">{message(saveRule.error)}</p>
        ) : null}
        {rules.isPending ? <p className="mt-3 text-muted">Loading alert rules…</p> : null}
        <div className="mt-3 divide-y divide-grid-border">
          {rules.data?.map((rule) => (
            <div key={rule.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
              <div>
                <p className="text-body font-medium text-ink">{rule.name}</p>
                <p className="text-label text-muted">
                  {rule.metric} {rule.operator} {rule.threshold_value} · {rule.severity} ·{' '}
                  {rule.enabled ? 'enabled' : 'disabled'}
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  variant="secondary"
                  onClick={() => {
                    setEditingId(rule.id)
                    setDraft({
                      name: rule.name,
                      metric: rule.metric as AlertMetric,
                      operator: rule.operator as AlertRuleInput['operator'],
                      threshold_value: rule.threshold_value,
                      baseline_multiplier: rule.baseline_multiplier,
                      window_seconds: rule.window_seconds,
                      min_samples: rule.min_samples,
                      clear_window_seconds: rule.clear_window_seconds,
                      severity: rule.severity,
                      enabled: rule.enabled,
                      description: rule.description,
                    })
                  }}
                >
                  Edit
                </Button>
                <Button
                  variant="secondary"
                  disabled={toggleRule.isPending}
                  onClick={() => toggleRule.mutate({ id: rule.id, enabled: !rule.enabled })}
                >
                  {rule.enabled ? 'Disable' : 'Enable'}
                </Button>
                <Button
                  variant="secondary"
                  disabled={copyRule.isPending}
                  onClick={() => copyRule.mutate(rule.id)}
                >
                  Copy
                </Button>
                <Button
                  variant="secondary"
                  disabled={testTargetId === ''}
                  onClick={() => testRule.mutate({ id: rule.id, targetId: Number(testTargetId) })}
                >
                  Test
                </Button>
                <Button
                  variant="secondary"
                  disabled={removeRule.isPending}
                  onClick={() => removeRule.mutate(rule.id)}
                >
                  Delete
                </Button>
              </div>
            </div>
          ))}
        </div>
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <label className={FIELD}>
            Test target
            <select
              className={INPUT}
              value={testTargetId}
              onChange={(event) => setTestTargetId(event.target.value)}
            >
              <option value="">Select target</option>
              {targetsData.map((target) => (
                <option key={target.id} value={target.id}>
                  {target.name} ({target.host_or_ip})
                </option>
              ))}
            </select>
          </label>
          {testRule.data ? (
            <p className="text-label text-muted">
              Test: {testRule.data.eligible ? 'eligible' : 'not enough samples'} ·{' '}
              {testRule.data.triggered ? 'triggered' : 'not triggered'} ·{' '}
              {testRule.data.sample_count} samples
            </p>
          ) : null}
        </div>
        {testRule.error || copyRule.error || removeRule.error ? (
          <p className="mt-2 text-label text-status-down">
            {message(testRule.error) ?? message(copyRule.error) ?? message(removeRule.error)}
          </p>
        ) : null}
      </Card>

      <Card>
        <h2 className="text-card-title">Maintenance windows</h2>
        <form className="mt-3 grid gap-3 md:grid-cols-6" onSubmit={submitWindow}>
          <label className={FIELD}>
            Name
            <input
              className={INPUT}
              required
              value={windowName}
              onChange={(event) => setWindowName(event.target.value)}
            />
          </label>
          <label className={FIELD}>
            Scope
            <select
              className={INPUT}
              value={windowTargetId}
              onChange={(event) => setWindowTargetId(event.target.value)}
            >
              <option value="">All targets</option>
              {targetsData.map((target) => (
                <option key={target.id} value={target.id}>
                  {target.name}
                </option>
              ))}
            </select>
          </label>
          <label className={FIELD}>
            Site (optional)
            <input
              className={INPUT}
              value={windowSite}
              disabled={windowTargetId !== ''}
              onChange={(event) => setWindowSite(event.target.value)}
              placeholder="Leave blank for all targets"
            />
          </label>
          <label className={FIELD}>
            Starts
            <input
              className={INPUT}
              type="datetime-local"
              required
              value={windowStarts}
              onChange={(event) => setWindowStarts(event.target.value)}
            />
          </label>
          <label className={FIELD}>
            Ends
            <input
              className={INPUT}
              type="datetime-local"
              required
              value={windowEnds}
              onChange={(event) => setWindowEnds(event.target.value)}
            />
          </label>
          <div className="flex items-end">
            <Button type="submit" disabled={saveWindow.isPending}>
              {editingWindowId === null ? 'Schedule' : 'Save window'}
            </Button>
            {editingWindowId !== null ? (
              <Button
                variant="secondary"
                onClick={() => {
                  setEditingWindowId(null)
                  setWindowName('')
                  setWindowStarts('')
                  setWindowEnds('')
                  setWindowSite('')
                  setWindowTargetId('')
                }}
              >
                Cancel
              </Button>
            ) : null}
          </div>
        </form>
        {saveWindow.error ? (
          <p className="mt-2 text-label text-status-down">{message(saveWindow.error)}</p>
        ) : null}
        {maintenance.isPending ? (
          <p className="mt-2 text-label text-muted">Loading maintenance windows…</p>
        ) : null}
        <div className="mt-3 divide-y divide-grid-border">
          {maintenance.data?.map((window) => (
            <div key={window.id} className="flex items-center justify-between gap-2 py-2">
              <p className="text-body text-ink">
                {window.name} ·{' '}
                {window.target_id !== null
                  ? `target #${String(window.target_id)}`
                  : (window.site ?? 'all targets')}{' '}
                · {formatShortTime(window.starts_at)} – {formatShortTime(window.ends_at)}
              </p>
              <div className="flex gap-2">
                <Button variant="secondary" onClick={() => editWindow(window)}>
                  Edit
                </Button>
                <Button
                  variant="secondary"
                  disabled={removeWindow.isPending}
                  onClick={() => removeWindow.mutate(window.id)}
                >
                  Remove
                </Button>
              </div>
            </div>
          ))}
        </div>
        {removeWindow.error ? (
          <p className="mt-2 text-label text-status-down">{message(removeWindow.error)}</p>
        ) : null}
      </Card>

      <Card>
        <h2 className="text-card-title">Target dependencies</h2>
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <label className={FIELD}>
            Downstream target
            <select
              className={INPUT}
              value={dependencyTargetId}
              onChange={(event) => setDependencyTargetId(event.target.value)}
            >
              <option value="">Select target</option>
              {targetsData.map((target) => (
                <option key={target.id} value={target.id}>
                  {target.name}
                </option>
              ))}
            </select>
          </label>
          <label className={FIELD}>
            Depends on
            <select
              className={INPUT}
              value={upstreamId}
              onChange={(event) => setUpstreamId(event.target.value)}
            >
              <option value="">Select upstream target</option>
              {targetsData
                .filter((target) => target.id !== selectedDependencyTarget)
                .map((target) => (
                  <option key={target.id} value={target.id}>
                    {target.name} ({target.host_or_ip})
                  </option>
                ))}
            </select>
          </label>
          <Button
            disabled={dependencyTargetId === '' || upstreamId === '' || addDependency.isPending}
            onClick={() => addDependency.mutate()}
          >
            Add dependency
          </Button>
        </div>
        {addDependency.error ? (
          <p className="mt-2 text-label text-status-down">{message(addDependency.error)}</p>
        ) : null}
        <div className="mt-3 divide-y divide-grid-border">
          {dependencies.data?.map((dependency) => (
            <div
              key={`${dependency.target_id}-${dependency.depends_on_target_id}`}
              className="flex items-center justify-between gap-2 py-2"
            >
              <p className="text-body text-ink">
                {dependency.depends_on_name} ({dependency.depends_on_host})
              </p>
              <Button
                variant="secondary"
                disabled={removeDependency.isPending}
                onClick={() =>
                  removeDependency.mutate({
                    targetId: dependency.target_id,
                    dependsOnTargetId: dependency.depends_on_target_id,
                  })
                }
              >
                Remove
              </Button>
            </div>
          ))}
        </div>
        {dependencies.isPending && dependencyTargetId !== '' ? (
          <p className="mt-2 text-label text-muted">Loading target dependencies…</p>
        ) : null}
        {removeDependency.error ? (
          <p className="mt-2 text-label text-status-down">{message(removeDependency.error)}</p>
        ) : null}
      </Card>

      <Card>
        <h2 className="text-card-title">Monitor and retention health</h2>
        {operational.isPending ? <p className="mt-2 text-muted">Loading engine health…</p> : null}
        {probe ? (
          <div className="mt-2 grid gap-2 text-body text-ink sm:grid-cols-2 lg:grid-cols-4">
            <p>Probe backlog: {String(probe.due_probe_backlog ?? 'unknown')}</p>
            <p>Ingestion queue: {String(probe.ingest_queue_depth ?? 'unknown')}</p>
            <p>Dropped samples: {String(probe.ingest_dropped ?? 'unknown')}</p>
            <p>Failed flushes: {String(probe.ingest_failed_flushes ?? 'unknown')}</p>
            <p>Evaluation duration: {String(probe.evaluation_duration_seconds ?? 'unknown')}s</p>
            <p>Evaluation errors: {String(probe.evaluation_errors ?? 'unknown')}</p>
            <p>Last ingest error: {String(probe.ingest_last_error ?? 'none')}</p>
            <p>Retention last success: {String(retention?.last_success_at ?? 'not yet run')}</p>
            <p>Retention last error: {String(retention?.last_error ?? 'none')}</p>
          </div>
        ) : null}
      </Card>
    </div>
  )
}
