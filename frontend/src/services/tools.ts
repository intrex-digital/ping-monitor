/** The on-demand network tools. The run streams back over the live channel. */

import type {
  BgpView,
  DnsRecordType,
  LookupStatusResponse,
  ToolEvent,
  ToolName,
} from '@/types/tools'

import { request, requestBlob } from './api'

export interface RunStarted {
  readonly run_id: string
}

export interface ToolRunSnapshot {
  readonly run_id: string
  readonly tool: ToolName
  readonly status: 'running' | 'finished' | 'failed'
  readonly events: readonly ToolEvent[]
}

export function exportToolResult(
  title: string,
  columns: string[],
  rows: unknown[][],
): Promise<Blob> {
  return requestBlob('/api/tools/export/pdf', {
    method: 'POST',
    body: JSON.stringify({ title, columns, rows }),
  })
}

export function fetchLookupStatus(): Promise<LookupStatusResponse> {
  return request<LookupStatusResponse>('/api/tools/status')
}

export function fetchToolRun(runId: string): Promise<ToolRunSnapshot> {
  return request<ToolRunSnapshot>(`/api/tools/runs/${encodeURIComponent(runId)}`)
}

export function startPing(address: string, count: number): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/ping', {
    method: 'POST',
    body: JSON.stringify({ address, count }),
  })
}

export function startTraceroute(address: string): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/traceroute', {
    method: 'POST',
    body: JSON.stringify({ address }),
  })
}

export function startPathping(address: string): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/pathping', {
    method: 'POST',
    body: JSON.stringify({ address }),
  })
}

export function startNslookup(address: string): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/nslookup', {
    method: 'POST',
    body: JSON.stringify({ address }),
  })
}

export function startMacLookup(address: string): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/mac-lookup', {
    method: 'POST',
    body: JSON.stringify({ address }),
  })
}

export function startMxLookup(domain: string): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/mx-lookup', {
    method: 'POST',
    body: JSON.stringify({ domain }),
  })
}

export function startDnsLookup(
  query: string,
  recordType: DnsRecordType,
  resolver?: string,
): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/dns-lookup', {
    method: 'POST',
    body: JSON.stringify(
      resolver && resolver.trim()
        ? { query, record_type: recordType, resolver: resolver.trim() }
        : { query, record_type: recordType },
    ),
  })
}

export function startSntpLookup(organization?: string): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/sntp-lookup', {
    method: 'POST',
    body: organization ? JSON.stringify({ organization }) : undefined,
  })
}

export function startPortScan(target: string, ports?: string): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/port-scan', {
    method: 'POST',
    body: JSON.stringify(ports ? { target, ports } : { target }),
  })
}

export function startIpLookup(address: string): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/ip-lookup', {
    method: 'POST',
    body: JSON.stringify({ address }),
  })
}

export function startWhatIsMyIp(): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/whatismyip', {
    method: 'POST',
  })
}

export function startIpBlacklist(address: string): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/ip-blacklist', {
    method: 'POST',
    body: JSON.stringify({ address }),
  })
}

export function startDomainWhois(domain: string): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/domain-whois', {
    method: 'POST',
    body: JSON.stringify({ domain }),
  })
}

export function startBgpInfo(asn: string, view: BgpView): Promise<RunStarted> {
  return request<RunStarted>('/api/tools/bgp-info', {
    method: 'POST',
    body: JSON.stringify({ asn, view }),
  })
}
