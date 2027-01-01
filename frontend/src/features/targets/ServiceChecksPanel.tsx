import { useState } from 'react'
import type { FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { Badge, Button, Card, Input, QueryErrors } from '@/components'
import {
  createServiceCheck,
  deleteServiceCheck,
  fetchServiceCheckResults,
  fetchServiceCheckRollups,
  fetchServiceChecks,
  runServiceCheck,
  updateServiceCheck,
} from '@/services/serviceChecks'
import type { ServiceCheck, ServiceCheckInput, ServiceCheckKind } from '@/types/serviceCheck'
import { formatShortTime } from '@/utils/format'

const SELECT =
  'h-9 w-full rounded-control border border-border bg-surface px-3 text-body text-ink focus:border-primary focus:outline-none'

function initialConfig(
  kind: ServiceCheckKind,
  host: string,
  protocol: 'icmp' | 'tcp' | 'udp',
  port: number | null,
): Record<string, unknown> {
  const urlHost = host.includes(':') && !host.startsWith('[') ? `[${host}]` : host
  if (kind === 'http') {
    const scheme = protocol === 'tcp' && port === 443 ? 'https' : 'http'
    const authority = port === null ? urlHost : `${urlHost}:${String(port)}`
    return {
      url: `${scheme}://${authority}/`,
      expected_status_min: 200,
      expected_status_max: 499,
      max_response_bytes: 1048576,
    }
  }
  if (kind === 'dns') return { query_name: host, record_type: 'A', expected_answers: [] }
  if (kind === 'smtp') {
    const smtpPort =
      protocol === 'tcp' && port !== null && [25, 465, 587, 2525].includes(port) ? port : 25
    return {
      port: smtpPort,
      starttls: smtpPort !== 465,
      implicit_tls: smtpPort === 465,
    }
  }
  if (kind === 'tls') return { port: 443 }
  return { domain: host }
}

function ServiceCheckRow({
  check,
  onEdit,
}: {
  check: ServiceCheck
  onEdit: (check: ServiceCheck) => void
}) {
  const queryClient = useQueryClient()
  const result = useQuery({
    queryKey: ['service-check-results', check.id],
    queryFn: () => fetchServiceCheckResults(check.id),
    refetchInterval: 15_000,
  })
  const rollups = useQuery({
    queryKey: ['service-check-rollups', check.id],
    queryFn: () => fetchServiceCheckRollups(check.id),
    refetchInterval: 60_000,
  })
  const run = useMutation({
    mutationFn: () => runServiceCheck(check.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['service-check-results', check.id] })
      void queryClient.invalidateQueries({ queryKey: ['service-check-rollups', check.id] })
      void queryClient.invalidateQueries({ queryKey: ['incidents'] })
      void queryClient.invalidateQueries({ queryKey: ['targets'] })
    },
  })
  const toggle = useMutation({
    mutationFn: () => updateServiceCheck(check.id, { enabled: !check.enabled }),
    onSuccess: () =>
      void queryClient.invalidateQueries({ queryKey: ['service-checks', check.target_id] }),
  })
  const remove = useMutation({
    mutationFn: () => deleteServiceCheck(check.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['service-checks', check.target_id] })
      void queryClient.invalidateQueries({ queryKey: ['incidents'] })
    },
  })
  const latest = result.data?.[0]
  const expiryCritical =
    latest?.status === 'certificate_expired' || latest?.status === 'expiry_critical'
  const expiryWarning = expiryCritical || (latest?.status.startsWith('expiry_') ?? false)
  const totals = (rollups.data ?? []).reduce(
    (sum, point) => ({
      sent: sum.sent + point.sent_count,
      ok: sum.ok + point.ok_count,
      duration: sum.duration + point.total_duration_ms,
    }),
    { sent: 0, ok: 0, duration: 0 },
  )

  return (
    <li className="flex flex-col gap-2 rounded-control border border-border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <Badge
          tone={
            !check.enabled
              ? 'paused'
              : latest
                ? latest.ok
                  ? expiryWarning
                    ? expiryCritical
                      ? 'down'
                      : 'warning'
                    : 'up'
                  : 'down'
                : 'neutral'
          }
        >
          {!check.enabled
            ? 'Paused'
            : latest
              ? expiryWarning
                ? expiryCritical
                  ? 'Expiry critical'
                  : 'Expiry warning'
                : latest.ok
                  ? 'OK'
                  : 'Failed'
              : 'Pending'}
        </Badge>
        <span className="font-medium">{check.name}</span>
        <span className="text-label text-muted">
          {check.kind.toUpperCase()} · every {check.interval_seconds}s
        </span>
        {latest ? (
          <span className="text-label text-muted">
            {latest.status} · {latest.duration_ms} ms · {formatShortTime(latest.checked_at)}
          </span>
        ) : null}
        {totals.sent > 0 ? (
          <span className="text-label text-muted">
            24h: {totals.ok}/{totals.sent} OK · avg {Math.round(totals.duration / totals.sent)} ms
          </span>
        ) : null}
      </div>
      {latest?.error_detail ? (
        <p className="text-label text-status-down">{latest.error_detail}</p>
      ) : null}
      {latest?.details_json && check.kind === 'http' ? (
        <div className="rounded-control border border-border bg-background p-2 text-label text-muted">
          <span className="font-medium text-ink">HTTP response details:</span> status{' '}
          {String(latest.details_json.status_code ?? 'unknown')} · final URL{' '}
          {String(latest.details_json.final_url ?? 'unknown')} · redirects{' '}
          {String(latest.details_json.redirects ?? 0)} · response bytes{' '}
          {String(latest.details_json.response_bytes ?? 0)}
          {latest.details_json.tls_verified !== undefined
            ? ` · TLS verified ${latest.details_json.tls_verified ? 'yes' : 'no'}`
            : ''}
          {latest.details_json.truncated !== undefined
            ? ` · truncated ${latest.details_json.truncated ? 'yes' : 'no'}`
            : ''}
          {latest.details_json.keyword_present !== undefined
            ? ` · required keyword ${latest.details_json.keyword_present ? 'present' : 'missing'}`
            : ''}
          {latest.details_json.keyword_absent !== undefined
            ? ` · forbidden keyword ${latest.details_json.keyword_absent ? 'absent' : 'present'}`
            : ''}
        </div>
      ) : null}
      <QueryErrors
        items={[
          {
            resource: `${check.name} results`,
            isError: result.isError,
            error: result.error,
            onRetry: () => void result.refetch(),
          },
          {
            resource: `${check.name} rollups`,
            isError: rollups.isError,
            error: rollups.error,
            onRetry: () => void rollups.refetch(),
          },
        ]}
      />
      {run.isError || toggle.isError || remove.isError ? (
        <p role="alert" className="text-label text-status-down">
          Could not complete the service-check operation.
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          variant="secondary"
          onClick={() => run.mutate()}
          isLoading={run.isPending}
        >
          Run now
        </Button>
        <Button type="button" variant="secondary" onClick={() => onEdit(check)}>
          Edit
        </Button>
        <Button
          type="button"
          variant="secondary"
          onClick={() => toggle.mutate()}
          isLoading={toggle.isPending}
        >
          {check.enabled ? 'Pause' : 'Enable'}
        </Button>
        <Button
          type="button"
          variant="destructive"
          onClick={() => {
            if (window.confirm(`Delete service check "${check.name}"?`)) remove.mutate()
          }}
          isLoading={remove.isPending}
        >
          Delete
        </Button>
      </div>
    </li>
  )
}

export function ServiceChecksPanel({
  targetId,
  host,
  protocol,
  port,
}: {
  targetId: number
  host: string
  protocol: 'icmp' | 'tcp' | 'udp'
  port: number | null
}) {
  const queryClient = useQueryClient()
  const checks = useQuery({
    queryKey: ['service-checks', targetId],
    queryFn: () => fetchServiceChecks(targetId),
    refetchInterval: 15_000,
  })
  const [kind, setKind] = useState<ServiceCheckKind>('http')
  const [name, setName] = useState('')
  const [interval, setInterval] = useState('300')
  const [configText, setConfigText] = useState(() =>
    JSON.stringify(initialConfig('http', host, protocol, port), null, 2),
  )
  const [editing, setEditing] = useState<ServiceCheck | null>(null)
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: (input: ServiceCheckInput) =>
      editing === null
        ? createServiceCheck(input)
        : updateServiceCheck(editing.id, {
            name: input.name,
            config: input.config,
            interval_seconds: input.interval_seconds,
          }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['service-checks', targetId] })
      setEditing(null)
      setName('')
      setInterval('300')
      setKind('http')
      setConfigText(JSON.stringify(initialConfig('http', host, protocol, port), null, 2))
      setError(null)
    },
  })

  function editCheck(check: ServiceCheck) {
    setEditing(check)
    setName(check.name)
    setKind(check.kind)
    setInterval(String(check.interval_seconds))
    setConfigText(JSON.stringify(check.config_json, null, 2))
    setError(null)
  }

  function resetForm() {
    setEditing(null)
    setName('')
    setInterval('300')
    setKind('http')
    setConfigText(JSON.stringify(initialConfig('http', host, protocol, port), null, 2))
    setError(null)
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    try {
      const config = JSON.parse(configText) as Record<string, unknown>
      const input: ServiceCheckInput = {
        target_id: targetId,
        name: name.trim(),
        kind,
        config,
        interval_seconds: Number(interval),
        enabled: true,
      }
      save.mutate(input)
    } catch {
      setError('Configuration must be valid JSON.')
    }
  }

  return (
    <Card>
      <div className="flex flex-col gap-3">
        <div>
          <p className="text-section-title">Service checks</p>
          <p className="text-label text-muted">
            HTTP, DNS, SMTP, TLS and domain checks run independently from reachability. External
            destinations require external lookups to be enabled.
          </p>
        </div>
        <QueryErrors
          items={[
            {
              resource: 'service checks',
              isError: checks.isError,
              error: checks.error,
              onRetry: () => void checks.refetch(),
            },
          ]}
        />
        {checks.data && checks.data.length > 0 ? (
          <ul className="flex flex-col gap-2">
            {checks.data.map((check) => (
              <ServiceCheckRow key={check.id} check={check} onEdit={editCheck} />
            ))}
          </ul>
        ) : null}
        {checks.isSuccess && checks.data.length === 0 ? (
          <p className="text-body text-muted">No service checks configured for this target.</p>
        ) : null}
        <form className="flex flex-col gap-2 border-t border-border pt-3" onSubmit={handleSubmit}>
          <p className="text-label font-medium">
            {editing === null ? 'Add service check' : `Edit ${editing.name}`}
          </p>
          {error || save.isError ? (
            <p role="alert" className="text-label text-status-down">
              {error ??
                'Could not save the service check. Verify its configuration and egress settings.'}
            </p>
          ) : null}
          <div className="grid grid-cols-2 gap-2">
            <Input
              label="Name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              required
            />
            <Input
              label="Interval (30-86400 seconds)"
              inputMode="numeric"
              value={interval}
              onChange={(event) => setInterval(event.target.value)}
              required
            />
          </div>
          <label className="flex flex-col gap-1 text-label font-medium text-ink">
            Check type
            <select
              className={SELECT}
              value={kind}
              disabled={editing !== null}
              onChange={(event) => {
                const next = event.target.value as ServiceCheckKind
                setKind(next)
                setConfigText(JSON.stringify(initialConfig(next, host, protocol, port), null, 2))
              }}
            >
              <option value="http">HTTP(S)</option>
              <option value="dns">DNS</option>
              <option value="smtp">SMTP</option>
              <option value="tls">TLS certificate</option>
              <option value="domain">Domain expiry (RDAP)</option>
            </select>
          </label>
          <label className="flex flex-col gap-1 text-label font-medium text-ink">
            Configuration (JSON)
            <textarea
              aria-label="Service check configuration"
              className={`${SELECT} min-h-36 py-2 font-mono`}
              value={configText}
              onChange={(event) => setConfigText(event.target.value)}
              spellCheck={false}
            />
          </label>
          <p className="text-label text-muted">
            HTTP response size is capped at 1 MiB and redirects at 5. Use environment-variable
            references such as <code>{'${API_TOKEN}'}</code> for credentials; never include secrets
            in request bodies.
          </p>
          <div className="flex gap-2">
            <Button type="submit" isLoading={save.isPending} disabled={!name.trim()}>
              {editing === null ? 'Add check' : 'Save check'}
            </Button>
            {editing !== null ? (
              <Button type="button" variant="secondary" onClick={resetForm}>
                Cancel edit
              </Button>
            ) : null}
          </div>
        </form>
      </div>
    </Card>
  )
}
