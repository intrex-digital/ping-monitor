import { request, requestBlob } from './api'

export interface IpamPrefix {
  id: number
  cidr: string
  name: string
  family: 4 | 6
  address_count: string
  status: 'active' | 'reserved' | 'quarantine'
  source: 'iana' | 'rir' | 'isp' | 'internal' | 'other'
  source_reference: string | null
  allocation_date: string | null
  expiry_date: string | null
  customer_name: string | null
  parent_id: number | null
  site_id: number | null
  vrf: string
  vlan: string | null
  description: string | null
  tags: string[]
  created_at: string
  updated_at: string
}

export interface IpamMonitoringSettings {
  expiry_warning_days: number
  expiry_critical_days: number
  subnet_utilization_warning_percent: number
  address_utilization_warning_percent: number
}

export interface IpamUtilization {
  prefix_id: number
  cidr: string
  name: string
  customer_name: string | null
  child_prefix_count: number
  allocated_prefix_addresses: string
  total_addresses: string
  usable_addresses: string
  recorded_addresses: number
  subnet_utilization_percent: number
  address_utilization_percent: number
}

export interface IpamMonitoringAlert {
  kind: 'prefix_expiry' | 'address_expiry' | 'subnet_utilization' | 'address_utilization'
  severity: 'warning' | 'critical'
  prefix_id: number
  object_type: 'prefix' | 'address'
  object_id: number | null
  cidr: string
  address: string | null
  customer_name: string | null
  title: string
  detail: string
  days_remaining: number | null
  utilization_percent: number | null
}

export interface IpamMonitoring {
  settings: IpamMonitoringSettings
  checked_at: string
  alerts: IpamMonitoringAlert[]
  utilization: IpamUtilization[]
}

export interface IpamAuditEvent {
  id: number
  action: string
  object_type: string
  object_id: number | null
  prefix_id: number | null
  cidr: string | null
  address: string | null
  actor: string
  before_json: Record<string, unknown> | null
  after_json: Record<string, unknown> | null
  detail_json: Record<string, unknown>
  created_at: string
}

export interface IpamPrefixInput {
  cidr: string
  name: string
  status: IpamPrefix['status']
  source: Exclude<IpamPrefix['source'], 'iana'>
  source_reference?: string | null
  allocation_date?: string | null
  expiry_date?: string | null
  customer_name?: string | null
  parent_id?: number | null
  site_id?: number | null
  vrf: string
  vlan?: string | null
  description?: string | null
  tags: string[]
}

export interface IpamAddress {
  address: string
  state: 'network' | 'broadcast' | 'reserved' | 'allocated' | 'dhcp' | 'target' | 'free'
  reservation_id: number | null
  name: string | null
  dns_name: string | null
  usage: string | null
  device_type: string | null
  interface_name: string | null
  mac: string | null
  owner: string | null
  department: string | null
  location: string | null
  vlan: string | null
  ticket_reference: string | null
  customer_name: string | null
  allocation_date: string | null
  expiry_date: string | null
  site_id: number | null
  target_id: number | null
  target_name: string | null
  notes: string | null
  custom_fields: Record<string, string>
}

export interface IpamAddressPage {
  prefix_id: number
  cidr: string
  total_count: string
  cursor: string
  next_cursor: string | null
  page_size: number
  results: IpamAddress[]
}

export interface IpamAddressInput {
  name: string
  kind: 'reserved' | 'allocated' | 'dhcp'
  dns_name?: string | null
  usage?: string | null
  device_type?: string | null
  interface_name?: string | null
  mac?: string | null
  owner?: string | null
  department?: string | null
  location?: string | null
  vlan?: string | null
  ticket_reference?: string | null
  customer_name?: string | null
  allocation_date?: string | null
  expiry_date?: string | null
  site_id?: number | null
  target_id?: number | null
  notes?: string | null
  custom_fields: Record<string, string>
}

export interface IanaSpecialPrefix {
  prefix: string
  family: 4 | 6
  name: string
  rfc: string | null
  allocation_date: string | null
  termination_date: string | null
  source_allowed: boolean | null
  destination_allowed: boolean | null
  forwardable: boolean | null
  globally_reachable: boolean | null
  reserved_by_protocol: boolean | null
  source_url: string
  synced_at: string
}

export interface IanaSyncResult {
  records: number
  ipv4_records: number
  ipv6_records: number
  synced_at: string
}

export function fetchIpamPrefixes(query?: string): Promise<IpamPrefix[]> {
  const params = new URLSearchParams()
  if (query?.trim()) params.set('query', query.trim())
  const suffix = params.size > 0 ? `?${params.toString()}` : ''
  return request(`/api/ipam/prefixes${suffix}`)
}

export function createIpamPrefix(input: IpamPrefixInput): Promise<IpamPrefix> {
  return request('/api/ipam/prefixes', { method: 'POST', body: JSON.stringify(input) })
}

export function updateIpamPrefix(id: number, input: IpamPrefixInput): Promise<IpamPrefix> {
  return request(`/api/ipam/prefixes/${String(id)}`, {
    method: 'PUT',
    body: JSON.stringify(input),
  })
}

export function deleteIpamPrefix(id: number): Promise<void> {
  return request(`/api/ipam/prefixes/${String(id)}`, { method: 'DELETE' })
}

export function allocateIpamSubnet(
  parentId: number,
  input: {
    new_prefix: number
    name: string
    source: Exclude<IpamPrefix['source'], 'iana'>
    source_reference?: string | null
    allocation_date?: string | null
    expiry_date?: string | null
    customer_name?: string | null
    site_id?: number | null
    vlan?: string | null
    description?: string | null
  },
): Promise<IpamPrefix> {
  return request(`/api/ipam/prefixes/${String(parentId)}/subnets`, {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function fetchIpamAddresses(
  prefixId: number,
  cursor = '0',
  search?: string,
): Promise<IpamAddressPage> {
  const params = new URLSearchParams({ cursor, page_size: '100' })
  if (search?.trim()) params.set('search', search.trim())
  return request(`/api/ipam/prefixes/${String(prefixId)}/addresses?${params.toString()}`)
}

export function saveIpamAddress(
  prefixId: number,
  address: string,
  input: IpamAddressInput,
  reservationId?: number | null,
): Promise<IpamAddress> {
  const method = reservationId ? 'PUT' : 'POST'
  return request(
    `/api/ipam/prefixes/${String(prefixId)}/addresses/${encodeURIComponent(address)}/reservation`,
    { method, body: JSON.stringify(input) },
  )
}

export function deleteIpamAddress(prefixId: number, address: string): Promise<void> {
  return request(
    `/api/ipam/prefixes/${String(prefixId)}/addresses/${encodeURIComponent(address)}/reservation`,
    { method: 'DELETE' },
  )
}

export function fetchIanaSpecialPrefixes(query?: string): Promise<IanaSpecialPrefix[]> {
  const params = new URLSearchParams()
  if (query?.trim()) params.set('query', query.trim())
  const suffix = params.size > 0 ? `?${params.toString()}` : ''
  return request(`/api/ipam/iana${suffix}`)
}

export function syncIanaSpecialPrefixes(): Promise<IanaSyncResult> {
  return request('/api/ipam/iana/sync', { method: 'POST' })
}

export function fetchIpamMonitoring(): Promise<IpamMonitoring> {
  return request('/api/ipam/monitoring')
}

export function updateIpamMonitoringSettings(
  input: IpamMonitoringSettings,
): Promise<IpamMonitoringSettings> {
  return request('/api/ipam/monitoring/settings', {
    method: 'PUT',
    body: JSON.stringify(input),
  })
}

export function fetchIpamAuditEvents(prefixId?: number): Promise<IpamAuditEvent[]> {
  const params = new URLSearchParams({ limit: '100' })
  if (prefixId !== undefined) params.set('prefix_id', String(prefixId))
  return request(`/api/ipam/audit-events?${params.toString()}`)
}

export function exportIpamPrefixReservations(prefixId: number): Promise<Blob> {
  return requestBlob(`/api/ipam/prefixes/${String(prefixId)}/reservations.csv`)
}
