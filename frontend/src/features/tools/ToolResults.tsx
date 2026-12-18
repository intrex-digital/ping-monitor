import type { ReactNode } from 'react'

import { Badge } from '@/components'
import { statusLabel } from '@/features/tools/toolStatus'
import type { DiagnosticJob } from '@/types/diagnostics'
import type { MxRecord, PortScanRow, ToolEvent, ToolName } from '@/types/tools'
import { formatLatency, formatTime } from '@/utils/format'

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

function PingTable({ events }: { events: readonly ToolEvent[] }) {
  const rows = events.filter((event) => event.event === 'line')
  return (
    <TableShell
      caption="Ping per-packet results"
      headings={['#', 'Result', 'Responder', 'RTT', 'Status', 'Time']}
    >
      {rows.length === 0 ? (
        <EmptyRow columns={6} text="Waiting for the first packet..." />
      ) : (
        rows.map((event) => (
          <tr key={`${event.run_id}-${String(event.sequence)}`}>
            <Cell>{event.sequence}</Cell>
            <Cell>
              {event.outcome === 'reply'
                ? 'Reply'
                : event.outcome === 'timeout'
                  ? 'Timeout'
                  : 'Error'}
            </Cell>
            <Cell mono>{event.address ?? '-'}</Cell>
            <Cell>{formatLatency(event.rtt_ms ?? null)}</Cell>
            <Cell>
              <Status status={event.status_text} outcome={event.outcome} />
            </Cell>
            <Cell>{event.at ? formatTime(event.at) : '-'}</Cell>
          </tr>
        ))
      )}
    </TableShell>
  )
}

function TracerouteTable({ events }: { events: readonly ToolEvent[] }) {
  const rows = events.filter((event) => event.event === 'hop')
  return (
    <TableShell
      caption="Traceroute hop results"
      headings={['Hop', 'Responder', 'RTT', 'Status', 'Detail']}
    >
      {rows.length === 0 ? (
        <EmptyRow columns={5} text="Waiting for the first hop..." />
      ) : (
        rows.map((event) => (
          <tr key={`${event.run_id}-${String(event.hop)}`}>
            <Cell>{event.hop}</Cell>
            <Cell mono>{event.address ?? '*'}</Cell>
            <Cell>{event.outcome === 'timeout' ? '-' : formatLatency(event.rtt_ms ?? null)}</Cell>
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

function PathpingTable({ events }: { events: readonly ToolEvent[] }) {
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
        rows.map((event) => (
          <tr key={`${event.run_id}-${String(event.hop)}`}>
            <Cell>{event.hop}</Cell>
            <Cell mono>{event.address ?? '*'}</Cell>
            <Cell>{`${String(event.received ?? 0)}/${String(event.sent ?? 0)}`}</Cell>
            <Cell>{`${(event.loss_pct ?? 0).toFixed(1)}%`}</Cell>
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
        ))
      )}
    </TableShell>
  )
}

function NslookupTable({ event }: { event: ToolEvent | undefined }) {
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
          <tr key={address}>
            <Cell>{index + 1}</Cell>
            <Cell mono>{address}</Cell>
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

function MxLookupTable({ event }: { event: ToolEvent | undefined }) {
  const records: readonly MxRecord[] = event?.records ?? []
  return (
    <TableShell caption="DNS MX records" headings={['#', 'Preference', 'Mail exchanger', 'TTL']}>
      {records.length === 0 ? (
        <EmptyRow columns={4} text={event?.error ?? event?.detail ?? 'Waiting for the lookup...'} />
      ) : (
        records.map((record, index) => (
          <tr key={`${String(record.preference)}-${record.exchange}`}>
            <Cell>{index + 1}</Cell>
            <Cell>{record.preference}</Cell>
            <Cell mono>{record.exchange}</Cell>
            <Cell>{record.ttl} s</Cell>
          </tr>
        ))
      )}
    </TableShell>
  )
}

function SntpLookupTable({ event }: { event: ToolEvent | undefined }) {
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
  const rows = (event?.rows ?? []).filter(isPortScanRow)
  return (
    <div className="flex flex-col gap-3">
      <TableShell caption="Port scan summary" headings={['Target', 'Scope', 'Scanned', 'Summary']}>
        <tr>
          <Cell mono>{event?.address ?? '-'}</Cell>
          <Cell>{event?.scope ?? '-'}</Cell>
          <Cell>{event?.scanned ?? rows.length}</Cell>
          <Cell>{event?.error ?? event?.detail ?? 'Waiting for scan results...'}</Cell>
        </tr>
      </TableShell>
      {rows.length > 0 ? (
        <TableShell caption="Scanned TCP ports" headings={['Port', 'State', 'RTT', 'Detail']}>
          {rows.map((row) => (
            <tr key={row.port}>
              <Cell mono>{row.port}</Cell>
              <Cell>
                <Badge
                  tone={
                    row.state === 'open' ? 'up' : row.state === 'filtered' ? 'warning' : 'neutral'
                  }
                >
                  {row.state}
                </Badge>
              </Cell>
              <Cell>{typeof row.rtt_ms === 'number' ? formatLatency(row.rtt_ms) : '-'}</Cell>
              <Cell>{row.detail ?? '-'}</Cell>
            </tr>
          ))}
        </TableShell>
      ) : null}
    </div>
  )
}

function IpLookupTable({ event }: { event: ToolEvent | undefined }) {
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
    <TableShell caption="IP lookup results" headings={['Field', 'Value']}>
      {rows.map(([label, value]) => (
        <tr key={label}>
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
    <TableShell caption="Domain WHOIS results" headings={['Field', 'Value']}>
      {rows.map(([label, value]) => (
        <tr key={label}>
          <Cell>{label}</Cell>
          <Cell mono={label === 'Domain' || label === 'Name servers'}>{value}</Cell>
        </tr>
      ))}
    </TableShell>
  )
}

function BgpInfoTable({ event }: { event: ToolEvent | undefined }) {
  const view = event?.view ?? 'info'
  const heUrl = event?.he_net_url
  const validHeUrl =
    typeof heUrl === 'string' && heUrl.startsWith('https://bgp.he.net/') ? heUrl : null

  if (view === 'graph4' || view === 'graph6') {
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

  const rows = (event?.rows ?? [])
    .map(asRecord)
    .filter((r): r is Record<string, unknown> => r !== null)
  if (view === 'prefix4' || view === 'prefix6') {
    return (
      <TableShell
        caption="BGP originated prefixes"
        headings={['Prefix', 'Family', 'Origin', 'RPKI']}
      >
        {rows.length === 0 ? (
          <EmptyRow columns={4} text={event?.error ?? event?.detail ?? 'No prefixes returned.'} />
        ) : (
          rows.map((row, index) => (
            <tr key={`${String(row.prefix ?? index)}-${String(index)}`}>
              <Cell mono>{String(row.prefix ?? '-')}</Cell>
              <Cell>{String(row.af ?? '-')}</Cell>
              <Cell mono>{String(row.origin ?? '-')}</Cell>
              <Cell>{String(row.rpki ?? '-')}</Cell>
            </tr>
          ))
        )}
      </TableShell>
    )
  }

  if (view === 'peer4' || view === 'peer6') {
    return (
      <TableShell caption="BGP peers" headings={['Peer ASN', 'Family', 'Name', 'Country']}>
        {rows.length === 0 ? (
          <EmptyRow columns={4} text={event?.error ?? event?.detail ?? 'No peers returned.'} />
        ) : (
          rows.map((row, index) => (
            <tr key={`${String(row.peer_asn ?? index)}-${String(index)}`}>
              <Cell mono>{String(row.peer_asn ?? '-')}</Cell>
              <Cell>{String(row.af ?? '-')}</Cell>
              <Cell>{String(row.name ?? '-')}</Cell>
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
          <tr key={`${String(row.field ?? index)}-${String(index)}`}>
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
  macResult,
  mxResult,
  sntpResult,
  portResult,
  ipResult,
  whoisResult,
  bgpResult,
}: {
  tool: ToolName | null
  events: readonly ToolEvent[]
  lookupResult: ToolEvent | undefined
  macResult?: ToolEvent | undefined
  mxResult?: ToolEvent | undefined
  sntpResult?: ToolEvent | undefined
  portResult?: ToolEvent | undefined
  ipResult?: ToolEvent | undefined
  whoisResult?: ToolEvent | undefined
  bgpResult?: ToolEvent | undefined
}) {
  if (tool === 'ping') return <PingTable events={events} />
  if (tool === 'traceroute') return <TracerouteTable events={events} />
  if (tool === 'pathping') return <PathpingTable events={events} />
  if (tool === 'nslookup') return <NslookupTable event={lookupResult} />
  if (tool === 'mac_lookup') return <MacLookupTable event={macResult} />
  if (tool === 'mx_lookup') return <MxLookupTable event={mxResult} />
  if (tool === 'sntp_lookup') return <SntpLookupTable event={sntpResult} />
  if (tool === 'port_scan') return <PortScanTable event={portResult} />
  if (tool === 'ip_lookup') return <IpLookupTable event={ipResult} />
  if (tool === 'domain_whois') return <DomainWhoisTable event={whoisResult} />
  if (tool === 'bgp_info') return <BgpInfoTable event={bgpResult} />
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
