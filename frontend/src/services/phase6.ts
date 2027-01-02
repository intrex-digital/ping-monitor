import { request, requestBlob } from './api'

export interface IpamRange {
  cidr: string
  network: string
  broadcast: string
  first_usable: string | null
  last_usable: string | null
  usable_count: number
  total_count: number
}

export interface IpReservation {
  id: number
  subnet: string
  address: string
  name: string
  kind: 'reserved' | 'allocated' | 'dhcp'
  mac: string | null
  owner: string | null
  notes: string | null
  target_id: number | null
  site_id: number | null
  created_at: string
  updated_at: string
}

export interface IpamAllocation {
  reserved_addresses: IpReservation[]
  free_addresses: string[]
  conflicts: string[]
  reservation_conflicts: string[]
}

export interface DiscoveryResult {
  address: string
  hostname: string | null
  mac: string | null
  vendor: string | null
  responsive: boolean
  latency_ms: number | null
  change_type: 'new' | 'changed' | 'unchanged' | 'missing'
  details_json: Record<string, unknown> | null
}

export interface DiscoveryRun {
  id: number
  subnet: string
  method: string
  port: number | null
  status: string
  started_at: string
  finished_at: string | null
  total_addresses: number
  responsive_addresses: number
  error_detail: string | null
  results: DiscoveryResult[]
}

export interface MailHealth {
  domain: string
  spf: Record<string, unknown>
  dkim: Record<string, unknown> | null
  dmarc: Record<string, unknown>
  blocklists: Record<string, unknown>[]
  sources: string[]
  partial: boolean
}

export function calculateIpam(cidr: string): Promise<IpamRange> {
  return request('/api/phase6/ipam/calculate', {
    method: 'POST',
    body: JSON.stringify({ cidr }),
  })
}

export function fetchReservations(subnet?: string): Promise<IpReservation[]> {
  const query = subnet ? `?subnet=${encodeURIComponent(subnet)}` : ''
  return request(`/api/phase6/ipam/reservations${query}`)
}

export function createReservation(input: {
  subnet: string
  address: string
  name: string
  kind: 'reserved' | 'allocated' | 'dhcp'
  mac?: string | null
  owner?: string | null
  notes?: string | null
  target_id?: number | null
  site_id?: number | null
}): Promise<IpReservation> {
  return request('/api/phase6/ipam/reservations', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function deleteReservation(id: number): Promise<void> {
  return request(`/api/phase6/ipam/reservations/${String(id)}`, { method: 'DELETE' })
}

export function fetchAllocations(cidr: string): Promise<IpamAllocation> {
  return request('/api/phase6/ipam/allocations', {
    method: 'POST',
    body: JSON.stringify({ cidr }),
  })
}

export async function exportIpam(subnet?: string): Promise<Blob> {
  const query = subnet ? `?subnet=${encodeURIComponent(subnet)}` : ''
  return requestBlob(`/api/phase6/ipam/export.pdf${query}`)
}

export async function importIpam(file: File): Promise<{ imported: number; conflicts: number }> {
  const form = new FormData()
  form.append('file', file)
  return request('/api/phase6/ipam/import', { method: 'POST', body: form })
}

export function runDiscovery(
  cidr: string,
  method: 'icmp' | 'tcp',
  port?: number,
): Promise<DiscoveryRun> {
  return request('/api/phase6/discovery', {
    method: 'POST',
    body: JSON.stringify(port ? { cidr, method, port } : { cidr, method }),
  })
}

export function fetchDiscoveryRuns(): Promise<DiscoveryRun[]> {
  return request('/api/phase6/discovery/runs')
}

export function wakeOnLan(mac: string, subnet: string): Promise<Record<string, string>> {
  return request('/api/phase6/wol', {
    method: 'POST',
    body: JSON.stringify({ mac, subnet }),
  })
}

export function checkMailHealth(input: {
  domain: string
  dkim_selector?: string
  blocklist_ip?: string
  include_blocklists: boolean
}): Promise<MailHealth> {
  return request('/api/phase6/mail-health', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}
