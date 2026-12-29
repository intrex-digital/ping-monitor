import { useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import { ArrowUpRight, Search, Zap } from 'lucide-react'

import { Badge } from '@/components'
import { BgpGraph } from '@/features/tools/BgpGraph'
import { statusLabel } from '@/features/tools/toolStatus'
import type { DiagnosticJob } from '@/types/diagnostics'
import type {
  DnsblRow,
  DnsRecord,
  MxRecord,
  PortScanRow,
  PublicIpRow,
  SntpPoolRow,
  ToolEvent,
  ToolName,
} from '@/types/tools'
import { formatLatency, formatTime } from '@/utils/format'

export interface ToolPivotHandler {
  (tool: ToolName, value: string, extra?: { recordType?: string; bgpView?: string }): void
}

function Status({ status, outcome }: { status?: string | null; outcome?: string }) {
  const label = statusLabel(status, outcome)
  return <Badge tone={label.tone}>{label.label}</Badge>
}

function TableShell({
  caption,
  headings,
  children,
}: {
  caption: string
  headings: readonly string[]
  children: ReactNode
}) {
  return (
    <div className="overflow-x-auto rounded-control border border-border">
      <table className="w-full min-w-[720px] border-collapse text-table">
        <caption className="sr-only">{caption}</caption>
        <thead className="bg-grid-header text-grid-header-text">
          <tr>
            {headings.map((heading) => (
              <th
                key={heading}
                className="border-r border-white/25 px-3 py-2 text-left last:border-r-0"
              >
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>{children}</tbody>
      </table>
    </div>
  )
}

function Cell({ children, mono = false }: { children: ReactNode; mono?: boolean }) {
  return (
    <td className={`border-t border-grid-border px-3 py-1.5 align-top ${mono ? 'font-mono' : ''}`}>
      {children}
    </td>
  )
}

function EmptyRow({ columns, text }: { columns: number; text: string }) {
  return (
    <tr>
      <td colSpan={columns} className="px-3 py-4 text-muted">
        {text}
      </td>
    </tr>
  )
}

function KpiCard({
  label,
  value,
  sub,
  tone,
}: {
  label: string
  value: string
  sub?: string
  tone?: 'up' | 'down' | 'warning'
}) {
  const valueClass =
    tone === 'up'
      ? 'text-status-up'
      : tone === 'down'
        ? 'text-status-down'
        : tone === 'warning'
          ? 'text-status-warning'
          : 'text-ink'
  return (
    <div className="rounded-control border border-border bg-background/60 px-3 py-2">
      <p className="text-[11px] font-medium uppercase tracking-wide text-muted">{label}</p>
      <p className={`mt-0.5 font-mono text-body font-semibold ${valueClass}`}>{value}</p>
      {sub ? <p className="mt-0.5 truncate text-[11px] text-muted">{sub}</p> : null}
    </div>
  )
}

function PivotButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="ml-1.5 inline-flex items-center gap-0.5 rounded-full border border-border bg-surface px-1.5 py-0.5 font-sans text-[11px] font-medium text-primary transition-colors hover:border-primary hover:bg-background"
    >
      {label}
      <ArrowUpRight aria-hidden="true" className="size-3" />
    </button>
  )
}

function RttBar({ value, max }: { value: number | null | undefined; max: number }) {
  if (typeof value !== 'number' || Number.isNaN(value)) {
    return <span className="text-muted">-</span>
  }
  const pct = max > 0 ? Math.max(6, Math.min(100, Math.round((value / max) * 100))) : 50
  const barTone =
    value >= 150 ? 'bg-status-down' : value >= 75 ? 'bg-status-warning' : 'bg-status-up'
  return (
    <div className="flex min-w-28 items-center gap-2">
      <span className="w-12 shrink-0 tabular-nums">{formatLatency(value)}</span>
      <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-border">
        <span
          className={`block h-full rounded-full transition-all duration-300 ${barTone}`}
          style={{ width: `${String(pct)}%` }}
        />
      </span>
    </div>
  )
}

function isIpLiteral(value: string): boolean {
  const trimmed = value.trim()
  return (
    /^\d{1,3}(?:\.\d{1,3}){3}$/.test(trimmed) ||
    (trimmed.includes(':') && /^[0-9a-fA-F:]+$/.test(trimmed))
  )
}

function PingTable({
  events,
  onPivot,
}: {
  events: readonly ToolEvent[]
  onPivot?: ToolPivotHandler
}) {
  const rows = events.filter((event) => event.event === 'line')
  const rtts = rows
    .map((r) => r.rtt_ms)
    .filter((v): v is number => typeof v === 'number' && !Number.isNaN(v))
  const maxRtt = rtts.length > 0 ? Math.max(...rtts, 1) : 1
  const minRtt = rtts.length > 0 ? Math.min(...rtts) : null
  const avgRtt = rtts.length > 0 ? rtts.reduce((a, b) => a + b, 0) / rtts.length : null
  const replyCount = rows.filter((r) => r.outcome === 'reply').length
  const lossPct = rows.length > 0 ? ((rows.length - replyCount) / rows.length) * 100 : 0

  return (
    <div className="flex flex-col gap-3">
      {rows.length > 0 ? (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <KpiCard
            label="Replies"
            value={`${String(replyCount)}/${String(rows.length)}`}
            tone={replyCount === rows.length ? 'up' : replyCount === 0 ? 'down' : 'warning'}
          />
          <KpiCard
            label="Loss"
            value={`${lossPct.toFixed(1)}%`}
            tone={lossPct === 0 ? 'up' : lossPct >= 50 ? 'down' : 'warning'}
          />
          <KpiCard
            label="Min / Avg"
            value={`${formatLatency(minRtt)} / ${formatLatency(avgRtt)}`}
          />
          <KpiCard label="Max RTT" value={formatLatency(rtts.length > 0 ? maxRtt : null)} />
        </div>
      ) : null}
      <TableShell
        caption="Ping per-packet results"
        headings={['#', 'Result', 'Responder', 'RTT', 'Status', 'Time']}
      >
        {rows.length === 0 ? (
          <EmptyRow columns={6} text="Waiting for the first packet..." />
        ) : (
          rows.map((event) => (
            <tr
              key={`${event.run_id}-${String(event.sequence)}`}
              className="transition-colors hover:bg-grid-hover"
            >
              <Cell>{event.sequence}</Cell>
              <Cell>
                {event.outcome === 'reply'
                  ? 'Reply'
                  : event.outcome === 'timeout'
                    ? 'Timeout'
                    : 'Error'}
              </Cell>
              <Cell mono>
                {event.address ?? '-'}
                {onPivot && event.address && isIpLiteral(event.address) ? (
                  <PivotButton label="IP" onClick={() => onPivot('ip_lookup', event.address!)} />
                ) : null}
              </Cell>
              <Cell>
                <RttBar value={event.rtt_ms} max={maxRtt} />
              </Cell>
              <Cell>
                <Status status={event.status_text} outcome={event.outcome} />
              </Cell>
              <Cell>{event.at ? formatTime(event.at) : '-'}</Cell>
            </tr>
          ))
        )}
      </TableShell>
    </div>
  )
}

function TracerouteTable({
  events,
  onPivot,
}: {
  events: readonly ToolEvent[]
  onPivot?: ToolPivotHandler
}) {
  const rows = events.filter((event) => event.event === 'hop')
  const maxRtt = Math.max(
    1,
    ...rows
      .map((r) => r.rtt_ms)
      .filter((v): v is number => typeof v === 'number' && !Number.isNaN(v)),
  )
  return (
    <TableShell
      caption="Traceroute hop results"
      headings={['Hop', 'Responder', 'RTT', 'Status', 'Detail']}
    >
      {rows.length === 0 ? (
        <EmptyRow columns={5} text="Waiting for the first hop..." />
      ) : (
        rows.map((event) => (
          <tr
            key={`${event.run_id}-${String(event.hop)}`}
            className="transition-colors hover:bg-grid-hover"
          >
            <Cell>{event.hop}</Cell>
            <Cell mono>
              {event.address ?? '*'}
              {onPivot && event.address && isIpLiteral(event.address) ? (
                <PivotButton label="IP" onClick={() => onPivot('ip_lookup', event.address!)} />
              ) : null}
            </Cell>
            <Cell>
              {event.outcome === 'timeout' ? '-' : <RttBar value={event.rtt_ms} max={maxRtt} />}
            </Cell>
            <Cell>
              <Status status={event.status_text} outcome={event.outcome} />
            </Cell>
            <Cell>
              {event.outcome === 'timeout'
                ? 'No TTL reply (filtered or silent)'
                : event.outcome === 'hop'
                  ? 'Router replied; TTL expired is normal'
                  : (event.error ?? '-')}
            </Cell>
          </tr>
        ))
      )}
    </TableShell>
  )
}

function PathpingTable({
  events,
  onPivot,
}: {
  events: readonly ToolEvent[]
  onPivot?: ToolPivotHandler
}) {
  const rows = events.filter((event) => event.event === 'hop')
  return (
    <TableShell
      caption="Pathping per-hop statistics"
      headings={[
        'Hop',
        'Responder',
        'Sent/Recv',
        'Loss',
        'Min',
        'Avg',
        'Max',
        'Jitter',
        'Status',
        'Note',
      ]}
    >
      {rows.length === 0 ? (
        <EmptyRow columns={10} text="Waiting for the first hop..." />
      ) : (
        rows.map((event) => {
          const loss = event.loss_pct ?? 0
          const lossTone =
            loss >= 50 ? 'bg-status-down' : loss > 0 ? 'bg-status-warning' : 'bg-status-up'
          return (
            <tr
              key={`${event.run_id}-${String(event.hop)}`}
              className="transition-colors hover:bg-grid-hover"
            >
              <Cell>{event.hop}</Cell>
              <Cell mono>
                {event.address ?? '*'}
                {onPivot && event.address && isIpLiteral(event.address) ? (
                  <PivotButton label="IP" onClick={() => onPivot('ip_lookup', event.address!)} />
                ) : null}
              </Cell>
              <Cell>{`${String(event.received ?? 0)}/${String(event.sent ?? 0)}`}</Cell>
              <Cell>
                <div className="flex min-w-20 items-center gap-1.5">
                  <span className="w-10 shrink-0 tabular-nums">{`${loss.toFixed(1)}%`}</span>
                  <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-border">
                    <span
                      className={`block h-full rounded-full ${lossTone}`}
                      style={{
                        width: `${String(Math.max(loss > 0 ? 10 : 100, Math.min(100, loss || 100)))}%`,
                      }}
                    />
                  </span>
                </div>
              </Cell>
              <Cell>{formatLatency(event.min_rtt_ms ?? null)}</Cell>
              <Cell>{formatLatency(event.avg_rtt_ms ?? null)}</Cell>
              <Cell>{formatLatency(event.max_rtt_ms ?? null)}</Cell>
              <Cell>{formatLatency(event.jitter_ms ?? null)}</Cell>
              <Cell>
                <Status status={event.status_text} outcome={event.outcome} />
              </Cell>
              <Cell>
                {event.outcome === 'timeout'
                  ? 'No TTL reply'
                  : event.outcome === 'hop'
                    ? '-'
                    : (event.detail ?? '-')}
              </Cell>
            </tr>
          )
        })
      )}
    </TableShell>
  )
}

function NslookupTable({
  event,
  onPivot,
}: {
  event: ToolEvent | undefined
  onPivot?: ToolPivotHandler
}) {
  const addresses = event?.addresses ?? []
  return (
    <TableShell
      caption="NSLookup address results"
      headings={['#', 'Address', 'Query', 'Resolver', 'Lookup time', 'Error']}
    >
      {addresses.length === 0 ? (
        <tr>
          <Cell>-</Cell>
          <Cell>No address returned</Cell>
          <Cell mono>{event?.query ?? '-'}</Cell>
          <Cell>{event?.resolver ?? 'system DNS'}</Cell>
          <Cell>{event?.lookup_ms === undefined ? '-' : `${event.lookup_ms.toFixed(2)} ms`}</Cell>
          <Cell>{event?.error ?? '-'}</Cell>
        </tr>
      ) : (
        addresses.map((address, index) => (
          <tr key={address} className="transition-colors hover:bg-grid-hover">
            <Cell>{index + 1}</Cell>
            <Cell mono>
              {address}
              {onPivot ? (
                <>
                  <PivotButton label="IP" onClick={() => onPivot('ip_lookup', address)} />
                  <PivotButton label="Ping" onClick={() => onPivot('ping', address)} />
                </>
              ) : null}
            </Cell>
            <Cell mono>{event?.query ?? '-'}</Cell>
            <Cell>{event?.resolver ?? 'system DNS'}</Cell>
            <Cell>{event?.lookup_ms === undefined ? '-' : `${event.lookup_ms.toFixed(2)} ms`}</Cell>
            <Cell>{event?.error ?? '-'}</Cell>
          </tr>
        ))
      )}
    </TableShell>
  )
}

function MacLookupTable({ event }: { event: ToolEvent | undefined }) {
  const assignment =
    event?.prefix === null || event?.prefix === undefined
      ? '-'
      : `${event.prefix} (${event.registry ?? '-'}, ${String(event.bits ?? '-')} bits)`
  return (
    <TableShell caption="MAC vendor lookup" headings={['Input', 'Vendor', 'Assignment', 'Note']}>
      <tr>
        <Cell mono>{event?.address ?? '-'}</Cell>
        <Cell>{event?.vendor ?? '-'}</Cell>
        <Cell mono>{assignment}</Cell>
        <Cell>{event?.detail ?? event?.error ?? 'Waiting for the lookup...'}</Cell>
      </tr>
    </TableShell>
  )
}

function isPublicIpRow(value: unknown): value is PublicIpRow {
  const row = asRecord(value)
  return (
    row !== null &&
    (row.family === 'IPv4' || row.family === 'IPv6') &&
    (row.status === 'available' || row.status === 'unavailable')
  )
}

function WhatIsMyIpTable({
  event,
  onPivot,
}: {
  event: ToolEvent | undefined
  onPivot?: ToolPivotHandler
}) {
  const rows = useMemo(() => (event?.rows ?? []).filter(isPublicIpRow), [event?.rows])
  return (
    <TableShell
      caption="PulseMonitor server public egress addresses"
      headings={['Family', 'Public address', 'Status', 'Source', 'Duration', 'Action']}
    >
      {rows.length === 0 ? (
        <EmptyRow columns={6} text={event?.error ?? 'Waiting for the egress lookup...'} />
      ) : (
        rows.map((row) => (
          <tr key={row.family} className="transition-colors hover:bg-grid-hover">
            <Cell>{row.family}</Cell>
            <Cell mono>{row.address ?? '-'}</Cell>
            <Cell>
              <Badge tone={row.status === 'available' ? 'up' : 'warning'}>
                {row.status === 'available' ? 'Available' : 'Unavailable'}
              </Badge>
            </Cell>
            <Cell>{row.source}</Cell>
            <Cell>{row.duration_ms.toFixed(2)} ms</Cell>
            <Cell>
              {row.address && onPivot ? (
                <PivotButton
                  label="Check blacklist"
                  onClick={() => onPivot('ip_blacklist', row.address!)}
                />
              ) : (
                (row.error ?? '-')
              )}
            </Cell>
          </tr>
        ))
      )}
    </TableShell>
  )
}

function isDnsblRow(value: unknown): value is DnsblRow {
  const row = asRecord(value)
  return (
    row !== null &&
    typeof row.name === 'string' &&
    typeof row.zone === 'string' &&
    (row.status === 'listed' ||
      row.status === 'clear' ||
      row.status === 'unsupported' ||
      row.status === 'unavailable')
  )
}

function IpBlacklistTable({ event }: { event: ToolEvent | undefined }) {
  const rows = useMemo(() => (event?.rows ?? []).filter(isDnsblRow), [event?.rows])
  const listedCount = rows.filter((row) => row.status === 'listed').length
  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <KpiCard label="Checked address" value={event?.address ?? '-'} />
        <KpiCard
          label="Listed sources"
          value={String(listedCount)}
          tone={listedCount > 0 ? 'warning' : 'up'}
        />
        <KpiCard
          label="Sources checked"
          value={String(
            rows.filter((row) => row.status === 'listed' || row.status === 'clear').length,
          )}
        />
        <KpiCard
          label="Overall"
          value={event?.detail ?? 'Waiting for the lookup...'}
          tone={event?.ok === false ? 'warning' : undefined}
        />
      </div>
      <TableShell
        caption="IP blacklist lookup results"
        headings={['DNS blocklist', 'Status', 'DNS response', 'Resolver', 'Duration', 'Details']}
      >
        {rows.length === 0 ? (
          <EmptyRow columns={6} text={event?.error ?? 'Waiting for DNS blocklist results...'} />
        ) : (
          rows.map((row) => (
            <tr key={row.source} className="transition-colors hover:bg-grid-hover">
              <Cell>
                <a
                  href={row.documentation_url}
                  target="_blank"
                  rel="noreferrer"
                  className="text-primary underline hover:no-underline"
                >
                  {row.name}
                </a>
                <p className="font-mono text-[11px] text-muted">{row.zone}</p>
              </Cell>
              <Cell>
                <Badge
                  tone={
                    row.status === 'clear' ? 'up' : row.status === 'listed' ? 'warning' : 'neutral'
                  }
                >
                  {row.status === 'clear'
                    ? 'Not listed'
                    : row.status === 'listed'
                      ? 'Listed'
                      : row.status === 'unsupported'
                        ? 'Unsupported'
                        : 'Unavailable'}
                </Badge>
              </Cell>
              <Cell mono>{row.response_codes.length ? row.response_codes.join(', ') : '-'}</Cell>
              <Cell mono>{row.resolver ?? '-'}</Cell>
              <Cell>{row.duration_ms.toFixed(2)} ms</Cell>
              <Cell>{row.error ?? '-'}</Cell>
            </tr>
          ))
        )}
      </TableShell>
      <p className="text-label text-muted">
        A “not listed” response applies only to these sources at this time. DNSBL data can be
        delayed or inaccurate; verify a listing with the provider before taking action.
      </p>
    </div>
  )
}

function DnsLookupTable({
  event,
  onPivot,
}: {
  event: ToolEvent | undefined
  onPivot?: ToolPivotHandler
}) {
  const records: readonly DnsRecord[] = useMemo(
    () => event?.dns_records ?? [],
    [event?.dns_records],
  )
  const [typeFilter, setTypeFilter] = useState<string>('ALL')
  const [textFilter, setTextFilter] = useState('')

  const typeCounts = useMemo(() => {
    const counts = new Map<string, number>()
    for (const rec of records) {
      counts.set(rec.type, (counts.get(rec.type) ?? 0) + 1)
    }
    return [...counts.entries()]
  }, [records])

  const filteredRecords = useMemo(() => {
    const q = textFilter.trim().toLowerCase()
    return records.filter((rec) => {
      if (typeFilter !== 'ALL' && rec.type !== typeFilter) return false
      if (!q) return true
      return (
        rec.type.toLowerCase().includes(q) ||
        rec.name.toLowerCase().includes(q) ||
        rec.value.toLowerCase().includes(q)
      )
    })
  }, [records, typeFilter, textFilter])

  return (
    <div className="flex flex-col gap-3">
      {event?.resolver ? (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <KpiCard
            label="Records found"
            value={String(records.length)}
            tone={records.length > 0 ? 'up' : event.error ? 'down' : undefined}
          />
          <KpiCard label="Record type" value={event.record_type ?? '-'} />
          <KpiCard
            label="Resolver"
            value={event.resolver}
            sub={
              event.fallback_used ? 'Secondary fallback used' : event.cached ? 'Cached' : undefined
            }
            tone={event.fallback_used ? 'warning' : undefined}
          />
          <KpiCard
            label="Lookup time"
            value={event.lookup_ms !== undefined ? `${event.lookup_ms.toFixed(1)} ms` : '-'}
          />
        </div>
      ) : null}

      {records.length > 1 && (typeCounts.length > 1 || records.length > 4) ? (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter DNS record types">
            <button
              type="button"
              onClick={() => setTypeFilter('ALL')}
              className={`rounded-full px-2.5 py-1 text-label font-medium transition-colors ${
                typeFilter === 'ALL'
                  ? 'bg-primary text-on-primary'
                  : 'border border-border bg-surface text-ink hover:bg-background'
              }`}
            >
              All ({records.length})
            </button>
            {typeCounts.map(([type, count]) => (
              <button
                key={type}
                type="button"
                onClick={() => setTypeFilter(type)}
                className={`rounded-full px-2.5 py-1 text-label font-medium transition-colors ${
                  typeFilter === type
                    ? 'bg-primary text-on-primary'
                    : 'border border-border bg-surface text-ink hover:bg-background'
                }`}
              >
                {type} ({count})
              </button>
            ))}
          </div>
          {records.length > 4 ? (
            <label className="relative flex items-center">
              <Search
                aria-hidden="true"
                className="pointer-events-none absolute left-2.5 size-3.5 text-muted"
              />
              <input
                type="search"
                aria-label="Filter DNS records"
                placeholder="Filter records..."
                value={textFilter}
                onChange={(e) => setTextFilter(e.target.value)}
                className="h-8 w-48 rounded-control border border-control-border bg-surface pl-8 pr-2.5 text-label text-ink"
              />
            </label>
          ) : null}
        </div>
      ) : null}

      <TableShell caption="DNS lookup records" headings={['Type', 'Name', 'Value', 'TTL']}>
        {filteredRecords.length === 0 ? (
          <EmptyRow
            columns={4}
            text={
              records.length > 0
                ? 'No DNS records match the current filter.'
                : (event?.error ?? event?.detail ?? 'Waiting for the lookup...')
            }
          />
        ) : (
          filteredRecords.map((record, index) => (
            <tr
              key={`${record.type}-${record.name}-${record.value}-${String(index)}`}
              className="transition-colors hover:bg-grid-hover"
            >
              <Cell>
                <Badge tone="neutral">{record.type}</Badge>
              </Cell>
              <Cell mono>{record.name}</Cell>
              <Cell mono>
                <span className="break-all">{record.value}</span>
                {onPivot && (record.type === 'A' || record.type === 'AAAA') ? (
                  <PivotButton label="IP" onClick={() => onPivot('ip_lookup', record.value)} />
                ) : null}
                {onPivot && record.type === 'MX' ? (
                  <PivotButton
                    label="Ping"
                    onClick={() => onPivot('ping', record.value.split(/\s+/).slice(-1)[0] ?? '')}
                  />
                ) : null}
              </Cell>
              <Cell>{record.ttl} s</Cell>
            </tr>
          ))
        )}
      </TableShell>
    </div>
  )
}

function MxLookupTable({
  event,
  onPivot,
}: {
  event: ToolEvent | undefined
  onPivot?: ToolPivotHandler
}) {
  const records: readonly MxRecord[] = event?.records ?? []
  return (
    <div className="flex flex-col gap-3">
      {event?.resolver ? (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          <KpiCard
            label="Mail exchangers"
            value={String(records.length)}
            tone={records.length > 0 ? 'up' : event.error ? 'down' : undefined}
          />
          <KpiCard
            label="Resolver"
            value={event.resolver}
            sub={
              event.fallback_used ? 'Secondary fallback used' : event.cached ? 'Cached' : undefined
            }
            tone={event.fallback_used ? 'warning' : undefined}
          />
          <KpiCard
            label="Lookup time"
            value={event.lookup_ms !== undefined ? `${event.lookup_ms.toFixed(1)} ms` : '-'}
          />
        </div>
      ) : null}
      <TableShell caption="DNS MX records" headings={['#', 'Preference', 'Mail exchanger', 'TTL']}>
        {records.length === 0 ? (
          <EmptyRow
            columns={4}
            text={event?.error ?? event?.detail ?? 'Waiting for the lookup...'}
          />
        ) : (
          records.map((record, index) => (
            <tr
              key={`${String(record.preference)}-${record.exchange}`}
              className="transition-colors hover:bg-grid-hover"
            >
              <Cell>{index + 1}</Cell>
              <Cell>{record.preference}</Cell>
              <Cell mono>
                {record.exchange}
                {onPivot ? (
                  <>
                    <PivotButton
                      label="DNS"
                      onClick={() => onPivot('dns_lookup', record.exchange, { recordType: 'A' })}
                    />
                    <PivotButton label="Ping" onClick={() => onPivot('ping', record.exchange)} />
                  </>
                ) : null}
              </Cell>
              <Cell>{record.ttl} s</Cell>
            </tr>
          ))
        )}
      </TableShell>
    </div>
  )
}

function isSntpPoolRow(value: unknown): value is SntpPoolRow {
  const rec = asRecord(value)
  return rec !== null && typeof rec.server === 'string'
}

function formatUtcStamp(value: string | null | undefined): string {
  if (!value) return '-'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const pad = (n: number, len = 2) => String(n).padStart(len, '0')
  return `${String(date.getUTCFullYear())}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())} ${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}:${pad(date.getUTCSeconds())}.${pad(date.getUTCMilliseconds(), 3)} UTC`
}

function SntpLookupTable({ event }: { event: ToolEvent | undefined }) {
  const poolRows = (event?.rows ?? []).filter(isSntpPoolRow)
  if (poolRows.length > 0) {
    const okRows = poolRows.filter((row) => !row.error && typeof row.delay_ms === 'number')
    const bestDelay =
      okRows.length > 0 ? Math.min(...okRows.map((r) => r.delay_ms as number)) : null
    const avgDelay =
      okRows.length > 0
        ? okRows.reduce((sum, r) => sum + (r.delay_ms as number), 0) / okRows.length
        : null
    const offsetRows = poolRows.filter((row) => !row.error && typeof row.offset_ms === 'number')
    const bestAbsOffset =
      offsetRows.length > 0
        ? Math.min(...offsetRows.map((r) => Math.abs(r.offset_ms as number)))
        : null

    return (
      <div className="flex flex-col gap-3">
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <KpiCard
            label="Responded"
            value={`${String(okRows.length)}/${String(poolRows.length)}`}
            tone={
              okRows.length === poolRows.length ? 'up' : okRows.length === 0 ? 'down' : 'warning'
            }
          />
          <KpiCard
            label="Fastest delay"
            value={bestDelay !== null ? `${bestDelay.toFixed(3)} ms` : '-'}
            tone={bestDelay !== null ? 'up' : undefined}
          />
          <KpiCard
            label="Average delay"
            value={avgDelay !== null ? `${avgDelay.toFixed(3)} ms` : '-'}
          />
          <KpiCard
            label="Closest |offset|"
            value={bestAbsOffset !== null ? `${bestAbsOffset.toFixed(3)} ms` : '-'}
          />
        </div>

        <TableShell
          caption="SNTP pool results"
          headings={[
            'Server',
            'Endpoint IP',
            'Network Time',
            'Local Start Time',
            'Local End Time',
            'Round Trip Delay',
            'Offset',
            'Status',
          ]}
        >
          {poolRows.map((row) => {
            const isFastest =
              okRows.length > 1 && !row.error && row.delay_ms !== null && row.delay_ms === bestDelay
            return (
              <tr
                key={`${row.server}-${row.endpoint_ip ?? 'none'}`}
                className="transition-colors hover:bg-grid-hover"
              >
                <Cell mono>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span>{row.server}</span>
                    {isFastest ? (
                      <span className="inline-flex items-center gap-0.5 rounded-full bg-status-up-bg px-1.5 py-0.5 font-sans text-[10px] font-semibold text-status-up">
                        <Zap aria-hidden="true" className="size-2.5" />
                        Fastest
                      </span>
                    ) : null}
                  </div>
                </Cell>
                <Cell mono>{row.endpoint_ip ?? '-'}</Cell>
                <Cell mono>{formatUtcStamp(row.network_time)}</Cell>
                <Cell mono>{formatUtcStamp(row.local_start_time)}</Cell>
                <Cell mono>{formatUtcStamp(row.local_end_time)}</Cell>
                <Cell>
                  {row.delay_ms === null || row.delay_ms === undefined
                    ? '-'
                    : `${row.delay_ms.toFixed(3)} ms`}
                </Cell>
                <Cell>
                  {row.offset_ms === null || row.offset_ms === undefined
                    ? '-'
                    : `${row.offset_ms >= 0 ? '+' : ''}${row.offset_ms.toFixed(3)} ms`}
                </Cell>
                <Cell>
                  {row.error ? (
                    <Badge tone="down">{row.error}</Badge>
                  ) : (
                    <Badge tone="up">
                      {row.stratum !== null && row.stratum !== undefined
                        ? `Stratum ${String(row.stratum)}`
                        : 'OK'}
                    </Badge>
                  )}
                </Cell>
              </tr>
            )
          })}
        </TableShell>
      </div>
    )
  }

  const rows: readonly (readonly [string, string])[] = [
    ['Server', event?.address ?? '-'],
    [
      'Stratum',
      event?.stratum === null || event?.stratum === undefined ? '-' : String(event.stratum),
    ],
    ['Reference', event?.reference ?? '-'],
    [
      'Offset',
      event?.offset_ms === null || event?.offset_ms === undefined
        ? '-'
        : `${event.offset_ms.toFixed(3)} ms`,
    ],
    [
      'Delay',
      event?.delay_ms === null || event?.delay_ms === undefined
        ? '-'
        : `${event.delay_ms.toFixed(3)} ms`,
    ],
    ['Server time', event?.server_time ?? '-'],
    ['Note', event?.error ?? event?.detail ?? 'Read-only; the clock was not changed'],
  ]
  return (
    <TableShell caption="SNTP time check" headings={['Field', 'Value']}>
      {rows.map(([label, value]) => (
        <tr key={label}>
          <Cell>{label}</Cell>
          <Cell mono={label === 'Server' || label === 'Reference'}>{value}</Cell>
        </tr>
      ))}
    </TableShell>
  )
}

function isPortScanRow(value: unknown): value is PortScanRow {
  const rec = asRecord(value)
  return rec !== null && typeof rec.port === 'number' && typeof rec.state === 'string'
}

function PortScanTable({ event }: { event: ToolEvent | undefined }) {
  const rows = useMemo(() => (event?.rows ?? []).filter(isPortScanRow), [event?.rows])
  const [stateFilter, setStateFilter] = useState<'all' | 'open' | 'closed' | 'filtered'>('all')

  const counts = useMemo(() => {
    let open = 0
    let closed = 0
    let filtered = 0
    for (const row of rows) {
      if (row.state === 'open') open += 1
      else if (row.state === 'closed') closed += 1
      else if (row.state === 'filtered') filtered += 1
    }
    return { open, closed, filtered }
  }, [rows])

  const visibleRows = useMemo(
    () => (stateFilter === 'all' ? rows : rows.filter((row) => row.state === stateFilter)),
    [rows, stateFilter],
  )

  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        <KpiCard label="Target" value={event?.address ?? '-'} sub={event?.scope} />
        <KpiCard
          label="Open"
          value={String(counts.open)}
          tone={counts.open > 0 ? 'up' : undefined}
        />
        <KpiCard label="Closed" value={String(counts.closed)} />
        <KpiCard
          label="Filtered"
          value={String(counts.filtered)}
          tone={counts.filtered > 0 ? 'warning' : undefined}
        />
      </div>

      {rows.length > 0 ? (
        <>
          <div className="flex flex-wrap gap-1.5" role="group" aria-label="Filter port states">
            {(
              [
                { id: 'all', label: `All (${String(rows.length)})` },
                { id: 'open', label: `Open (${String(counts.open)})` },
                { id: 'closed', label: `Closed (${String(counts.closed)})` },
                { id: 'filtered', label: `Filtered (${String(counts.filtered)})` },
              ] as const
            ).map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setStateFilter(item.id)}
                className={`rounded-full px-2.5 py-1 text-label font-medium transition-colors ${
                  stateFilter === item.id
                    ? 'bg-primary text-on-primary'
                    : 'border border-border bg-surface text-ink hover:bg-background'
                }`}
              >
                {item.label}
              </button>
            ))}
          </div>

          <TableShell caption="Scanned TCP ports" headings={['Port', 'State', 'RTT', 'Detail']}>
            {visibleRows.length === 0 ? (
              <EmptyRow columns={4} text={`No ${stateFilter} ports.`} />
            ) : (
              visibleRows.map((row) => (
                <tr key={row.port} className="transition-colors hover:bg-grid-hover">
                  <Cell mono>{row.port}</Cell>
                  <Cell>
                    <Badge
                      tone={
                        row.state === 'open'
                          ? 'up'
                          : row.state === 'filtered'
                            ? 'warning'
                            : 'neutral'
                      }
                    >
                      {row.state}
                    </Badge>
                  </Cell>
                  <Cell>{typeof row.rtt_ms === 'number' ? formatLatency(row.rtt_ms) : '-'}</Cell>
                  <Cell>{row.detail ?? '-'}</Cell>
                </tr>
              ))
            )}
          </TableShell>
        </>
      ) : (
        <TableShell
          caption="Port scan summary"
          headings={['Target', 'Scope', 'Scanned', 'Summary']}
        >
          <tr>
            <Cell mono>{event?.address ?? '-'}</Cell>
            <Cell>{event?.scope ?? '-'}</Cell>
            <Cell>{event?.scanned ?? rows.length}</Cell>
            <Cell>{event?.error ?? event?.detail ?? 'Waiting for scan results...'}</Cell>
          </tr>
        </TableShell>
      )}
    </div>
  )
}

function IpLookupTable({
  event,
  onPivot,
}: {
  event: ToolEvent | undefined
  onPivot?: ToolPivotHandler
}) {
  const sourcesSummary =
    event?.sources && event.sources.length > 0
      ? event.sources
          .map((item) => `${item.source}: ${item.status}${item.error ? ` (${item.error})` : ''}`)
          .join(' | ')
      : '-'
  const countryLabel =
    event?.country && event?.country_code && event.country !== event.country_code
      ? `${event.country} (${event.country_code})`
      : event?.country || event?.country_code || null
  const location =
    [event?.city, event?.region, countryLabel, event?.postal].filter(Boolean).join(', ') || '-'
  const asnLabel =
    event?.asn && event?.as_domain ? `${event.asn} (${event.as_domain})` : (event?.asn ?? '-')
  const rows: readonly (readonly [string, string])[] = [
    ['Address', event?.address ?? '-'],
    ['Query', event?.query ?? '-'],
    ['Scope', event?.scope ?? event?.classification ?? '-'],
    ['Hostname', event?.hostname ?? '-'],
    ['Location', location],
    ['Continent', event?.continent ?? '-'],
    ['Coordinates', event?.coordinates ?? '-'],
    ['Timezone', event?.timezone ?? '-'],
    ['ASN', asnLabel],
    ['Organisation / ISP', event?.org ?? event?.isp ?? '-'],
    ['Anycast', event?.anycast === true ? 'Yes' : event?.anycast === false ? 'No' : '-'],
    ['Network / CIDR', event?.cidr ?? '-'],
    ['Handle', event?.handle ?? '-'],
    ['Abuse contact', event?.abuse_contact ?? '-'],
    ['Registered', event?.registration_date ?? '-'],
    ['Bootstrap', event?.bootstrap ?? '-'],
    ['Sources', sourcesSummary],
    ['Attribution', event?.attribution ?? '-'],
    ['Note', event?.error ?? event?.detail ?? 'Waiting for the lookup...'],
  ]
  return (
    <div className="flex flex-col gap-3">
      {event?.address ? (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <KpiCard
            label="Address"
            value={event.address}
            sub={event.scope ?? event.classification}
          />
          <KpiCard
            label="Location"
            value={location !== '-' ? location : 'Unknown'}
            sub={event.timezone ?? undefined}
          />
          <KpiCard label="ASN" value={event.asn ?? '-'} sub={event.org ?? event.isp ?? undefined} />
          <div className="flex flex-col justify-between rounded-control border border-border bg-background/60 px-3 py-2">
            <p className="text-[11px] font-medium uppercase tracking-wide text-muted">
              Quick actions
            </p>
            <div className="mt-1 flex flex-wrap gap-1">
              {onPivot && event.asn ? (
                <PivotButton
                  label={`Graph ${event.asn}`}
                  onClick={() => onPivot('bgp_info', event.asn!, { bgpView: 'graph4' })}
                />
              ) : null}
              {onPivot ? (
                <PivotButton label="Ping" onClick={() => onPivot('ping', event.address!)} />
              ) : null}
              {onPivot && (event.scope ?? event.classification) === 'public' ? (
                <PivotButton
                  label="Blacklist"
                  onClick={() => onPivot('ip_blacklist', event.address!)}
                />
              ) : null}
            </div>
          </div>
        </div>
      ) : null}
      <TableShell caption="IP lookup results" headings={['Field', 'Value']}>
        {rows.map(([label, value]) => (
          <tr key={label} className="transition-colors hover:bg-grid-hover">
            <Cell>{label}</Cell>
            <Cell
              mono={
                label === 'Address' ||
                label === 'Hostname' ||
                label === 'Coordinates' ||
                label === 'Network / CIDR' ||
                label === 'Handle'
              }
            >
              {value}
            </Cell>
          </tr>
        ))}
      </TableShell>
    </div>
  )
}

function DomainWhoisTable({ event }: { event: ToolEvent | undefined }) {
  const rows: readonly (readonly [string, string])[] = [
    ['Domain', event?.domain ?? event?.address ?? '-'],
    ['Registrar', event?.registrar ?? '-'],
    ['Registrant', event?.registrant ?? '-'],
    ['Created', event?.creation_date ?? '-'],
    ['Expires', event?.expiration_date ?? '-'],
    ['Updated', event?.updated_date ?? '-'],
    [
      'Name servers',
      event?.name_servers && event.name_servers.length > 0 ? event.name_servers.join(', ') : '-',
    ],
    ['Status', event?.statuses && event.statuses.length > 0 ? event.statuses.join(', ') : '-'],
    ['Abuse contact', event?.abuse_contact ?? '-'],
    [
      'Source',
      event?.source
        ? `${event.source}${event.bootstrap ? ` (${event.bootstrap})` : ''}${event.cached ? ', cached' : ''}`
        : '-',
    ],
    ['Note', event?.error ?? event?.detail ?? 'Waiting for the lookup...'],
  ]
  return (
    <div className="flex flex-col gap-3">
      {event?.domain || event?.creation_date || event?.expiration_date ? (
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
          <KpiCard label="Created" value={event.creation_date ?? '-'} />
          <KpiCard label="Updated" value={event.updated_date ?? '-'} />
          <KpiCard label="Expires" value={event.expiration_date ?? '-'} />
        </div>
      ) : null}
      <TableShell caption="Domain WHOIS results" headings={['Field', 'Value']}>
        {rows.map(([label, value]) => (
          <tr key={label} className="transition-colors hover:bg-grid-hover">
            <Cell>{label}</Cell>
            <Cell mono={label === 'Domain' || label === 'Name servers'}>{value}</Cell>
          </tr>
        ))}
      </TableShell>
    </div>
  )
}

function BgpInfoTable({
  event,
  onSelectAsn,
}: {
  event: ToolEvent | undefined
  onSelectAsn?: (asn: string) => void
}) {
  const view = event?.view ?? 'info'
  const heUrl = event?.he_net_url
  const validHeUrl =
    typeof heUrl === 'string' && heUrl.startsWith('https://bgp.he.net/') ? heUrl : null

  const rows = (event?.rows ?? [])
    .map(asRecord)
    .filter((r): r is Record<string, unknown> => r !== null)

  if (view === 'graph4' || view === 'graph6') {
    if (event?.graph && event.graph.nodes.length > 0) {
      return (
        <div className="flex flex-col gap-3">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <KpiCard label="Total neighbours" value={String(event.graph.summary.total)} />
            <KpiCard
              label="Upstreams"
              value={String(event.graph.summary.upstreams)}
              tone="warning"
            />
            <KpiCard label="Peers" value={String(event.graph.summary.peers)} />
            <KpiCard
              label="Downstreams"
              value={String(event.graph.summary.downstreams)}
              tone="up"
            />
          </div>
          {event.note ? <p className="text-label text-muted">{event.note}</p> : null}
          <BgpGraph graph={event.graph} heNetUrl={validHeUrl} onSelectAsn={onSelectAsn} />
          {rows.length > 0 ? (
            <TableShell
              caption="BGP graph neighbours"
              headings={['Neighbour ASN', 'Description', 'Role', 'Family', 'Peers', 'Power']}
            >
              {rows.map((row, index) => (
                <tr
                  key={`${String(row.peer_asn ?? index)}-${String(index)}`}
                  className="transition-colors hover:bg-grid-hover"
                >
                  <Cell mono>
                    {String(row.peer_asn ?? '-')}
                    {onSelectAsn && typeof row.peer_asn === 'string' ? (
                      <PivotButton
                        label="Graph"
                        onClick={() => onSelectAsn(String(row.peer_asn))}
                      />
                    ) : null}
                  </Cell>
                  <Cell>{String(row.description ?? row.name ?? '-')}</Cell>
                  <Cell>
                    <Badge
                      tone={
                        row.role === 'downstream'
                          ? 'up'
                          : row.role === 'upstream'
                            ? 'warning'
                            : 'neutral'
                      }
                    >
                      {String(row.role ?? '-')}
                    </Badge>
                  </Cell>
                  <Cell>{String(row.af ?? '-')}</Cell>
                  <Cell>{String(row.peers ?? '-')}</Cell>
                  <Cell>{String(row.power ?? '-')}</Cell>
                </tr>
              ))}
            </TableShell>
          ) : null}
        </div>
      )
    }

    return (
      <TableShell
        caption="BGP propagation graph link"
        headings={['ASN', 'View', 'External graph', 'Note']}
      >
        <tr>
          <Cell mono>{event?.asn ?? event?.address ?? '-'}</Cell>
          <Cell>{view}</Cell>
          <Cell>
            {validHeUrl ? (
              <a
                href={validHeUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="font-mono text-primary underline"
              >
                {validHeUrl}
              </a>
            ) : (
              '-'
            )}
          </Cell>
          <Cell>{event?.note ?? event?.error ?? event?.detail ?? '-'}</Cell>
        </tr>
      </TableShell>
    )
  }

  if (view === 'prefix4' || view === 'prefix6') {
    return (
      <TableShell
        caption="BGP originated prefixes"
        headings={['Prefix', 'Family', 'Origin', 'Description', 'RPKI']}
      >
        {rows.length === 0 ? (
          <EmptyRow columns={5} text={event?.error ?? event?.detail ?? 'No prefixes returned.'} />
        ) : (
          rows.map((row, index) => (
            <tr
              key={`${String(row.prefix ?? index)}-${String(index)}`}
              className="transition-colors hover:bg-grid-hover"
            >
              <Cell mono>{String(row.prefix ?? '-')}</Cell>
              <Cell>{String(row.af ?? '-')}</Cell>
              <Cell mono>{String(row.origin ?? '-')}</Cell>
              <Cell>{String(row.description ?? '-')}</Cell>
              <Cell>{String(row.rpki ?? '-')}</Cell>
            </tr>
          ))
        )}
      </TableShell>
    )
  }

  if (view === 'peer4' || view === 'peer6') {
    return (
      <TableShell caption="BGP peers" headings={['Peer ASN', 'Family', 'Description', 'Country']}>
        {rows.length === 0 ? (
          <EmptyRow columns={4} text={event?.error ?? event?.detail ?? 'No peers returned.'} />
        ) : (
          rows.map((row, index) => (
            <tr
              key={`${String(row.peer_asn ?? index)}-${String(index)}`}
              className="transition-colors hover:bg-grid-hover"
            >
              <Cell mono>
                {String(row.peer_asn ?? '-')}
                {onSelectAsn && typeof row.peer_asn === 'string' ? (
                  <PivotButton label="Graph" onClick={() => onSelectAsn(String(row.peer_asn))} />
                ) : null}
              </Cell>
              <Cell>{String(row.af ?? '-')}</Cell>
              <Cell>{String(row.description ?? row.name ?? '-')}</Cell>
              <Cell>{String(row.country ?? '-')}</Cell>
            </tr>
          ))
        )}
      </TableShell>
    )
  }

  return (
    <TableShell caption="BGP ASN information" headings={['Field', 'Value']}>
      {rows.length === 0 ? (
        <EmptyRow columns={2} text={event?.error ?? event?.detail ?? 'Waiting for the lookup...'} />
      ) : (
        rows.map((row, index) => (
          <tr
            key={`${String(row.field ?? index)}-${String(index)}`}
            className="transition-colors hover:bg-grid-hover"
          >
            <Cell>{String(row.field ?? '-')}</Cell>
            <Cell mono={row.field === 'ASN' || row.field === 'Handle'}>
              {String(row.value ?? '-')}
            </Cell>
          </tr>
        ))
      )}
    </TableShell>
  )
}

export function ToolResults({
  tool,
  events,
  lookupResult,
  dnsResult,
  macResult,
  mxResult,
  sntpResult,
  portResult,
  ipResult,
  whoisResult,
  bgpResult,
  whatismyipResult,
  ipBlacklistResult,
  onSelectBgpAsn,
  onPivot,
}: {
  tool: ToolName | null
  events: readonly ToolEvent[]
  lookupResult: ToolEvent | undefined
  dnsResult?: ToolEvent | undefined
  macResult?: ToolEvent | undefined
  mxResult?: ToolEvent | undefined
  sntpResult?: ToolEvent | undefined
  portResult?: ToolEvent | undefined
  ipResult?: ToolEvent | undefined
  whoisResult?: ToolEvent | undefined
  bgpResult?: ToolEvent | undefined
  whatismyipResult?: ToolEvent | undefined
  ipBlacklistResult?: ToolEvent | undefined
  onSelectBgpAsn?: (asn: string) => void
  onPivot?: ToolPivotHandler
}) {
  if (tool === 'ping') return <PingTable events={events} onPivot={onPivot} />
  if (tool === 'traceroute') return <TracerouteTable events={events} onPivot={onPivot} />
  if (tool === 'pathping') return <PathpingTable events={events} onPivot={onPivot} />
  if (tool === 'nslookup') return <NslookupTable event={lookupResult} onPivot={onPivot} />
  if (tool === 'dns_lookup') return <DnsLookupTable event={dnsResult} onPivot={onPivot} />
  if (tool === 'mac_lookup') return <MacLookupTable event={macResult} />
  if (tool === 'mx_lookup') return <MxLookupTable event={mxResult} onPivot={onPivot} />
  if (tool === 'sntp_lookup') return <SntpLookupTable event={sntpResult} />
  if (tool === 'port_scan') return <PortScanTable event={portResult} />
  if (tool === 'ip_lookup') return <IpLookupTable event={ipResult} onPivot={onPivot} />
  if (tool === 'whatismyip') return <WhatIsMyIpTable event={whatismyipResult} onPivot={onPivot} />
  if (tool === 'ip_blacklist') return <IpBlacklistTable event={ipBlacklistResult} />
  if (tool === 'domain_whois') return <DomainWhoisTable event={whoisResult} />
  if (tool === 'bgp_info') return <BgpInfoTable event={bgpResult} onSelectAsn={onSelectBgpAsn} />
  return <p className="text-body text-muted">Waiting for a tool run...</p>
}

function asRecord(value: unknown): Record<string, unknown> | null {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null
}

function pathLabel(value: unknown): string {
  if (value === 'clear') return 'Clear'
  if (value === 'path-mtu-found') return 'Path MTU found'
  if (value === 'mtu-blackhole') return 'Possible MTU blackhole'
  if (value === 'icmp-filtered') return 'ICMP filtered'
  if (value === 'reply') return 'Reply'
  if (value === 'timeout') return 'No reply'
  if (value === 'fragmentation-needed') return 'Fragmentation needed'
  if (value === 'error') return 'Error'
  return typeof value === 'string' ? value : '-'
}

export function PathJobSummary({ job }: { job: DiagnosticJob }) {
  const summary = job.output_summary
  if (!summary) return null

  if (job.tool_type === 'pmtud') {
    const points = Array.isArray(summary.points)
      ? summary.points
          .map(asRecord)
          .filter((point): point is Record<string, unknown> => point !== null)
      : []
    return (
      <div className="mt-3">
        <div className="mb-2 flex flex-wrap gap-2 text-label">
          <Badge
            tone={
              summary.classification === 'clear'
                ? 'up'
                : String(summary.classification) === 'mtu-blackhole'
                  ? 'warning'
                  : 'neutral'
            }
          >
            {pathLabel(summary.classification)}
          </Badge>
          {summary.path_mtu !== null && summary.path_mtu !== undefined ? (
            <span className="rounded-full bg-background px-2 py-0.5">
              Path MTU {String(summary.path_mtu)} bytes
            </span>
          ) : null}
          {summary.blackhole === true ? <Badge tone="warning">Blackhole suspected</Badge> : null}
          {summary.probes !== undefined ? (
            <span className="rounded-full bg-background px-2 py-0.5">
              {String(summary.probes)} probes
            </span>
          ) : null}
        </div>
        <TableShell caption="PMTUD probe results" headings={['Size', 'DF', 'Result', 'RTT']}>
          {points.length === 0 ? (
            <EmptyRow columns={4} text="No MTU probe results." />
          ) : (
            points.map((point, index) => (
              <tr key={`${String(point.size)}-${String(index)}`}>
                <Cell>{String(point.size ?? '-')}</Cell>
                <Cell>{point.df === true ? 'Yes' : 'No'}</Cell>
                <Cell>{pathLabel(point.result)}</Cell>
                <Cell>{typeof point.rtt_ms === 'number' ? formatLatency(point.rtt_ms) : '-'}</Cell>
              </tr>
            ))
          )}
        </TableShell>
      </div>
    )
  }

  if (job.tool_type === 'tcp_probe') {
    return (
      <div className="mt-3">
        <TableShell
          caption="TCP timing result"
          headings={['Port', 'Outcome', 'SYN-to-SYN-ACK', 'Error']}
        >
          <tr>
            <Cell>{String(summary.port ?? '-')}</Cell>
            <Cell>{String(summary.outcome ?? '-')}</Cell>
            <Cell>
              {typeof summary.syn_to_syn_ack_ms === 'number'
                ? formatLatency(summary.syn_to_syn_ack_ms)
                : '-'}
            </Cell>
            <Cell>{String(summary.error ?? '-')}</Cell>
          </tr>
        </TableShell>
      </div>
    )
  }

  return null
}
