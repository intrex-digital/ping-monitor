import { request, requestBlob } from './api'

export interface IpamPrefix {
  id: number
  cidr: string
  name: string
  family: 4 | 6
  address_count: string
  status: 'active' | 'reserved' | 'quarantine' | 'released'
  source: 'iana' | 'rir' | 'isp' | 'internal' | 'other'
  source_reference: string | null
  allocation_date: string | null
  expiry_date: string | null
  customer_name: string | null
  released_at: string | null
  quarantine_until: string | null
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
  quarantine_days: number
}

export interface IpamCustomer {
  id: number
  name: string
  code: string | null
  primary_contact: string | null
  email: string | null
  abuse_email: string | null
  phone: string | null
  notes: string | null
  active: boolean
  created_at: string
  updated_at: string
}

export type IpamCustomerInput = Omit<IpamCustomer, 'id' | 'created_at' | 'updated_at'>

export interface IpamRegistryBlock {
  id: number
  prefix_id: number
  cidr: string
  prefix_name: string
  source_type: 'apnic' | 'upstream' | 'other'
  provider: string | null
  contract_reference: string | null
  netname: string | null
  date_received: string | null
  return_date: string | null
  notes: string | null
  created_at: string
  updated_at: string
}

export interface IpamAssignment {
  id: number
  prefix_id: number
  customer_id: number
  target_id: number | null
  assignment_kind: 'assignment' | 'sub-allocation'
  order_reference: string | null
  start_date: string
  notes: string | null
  customer_name: string
  customer_code: string | null
  status: 'active' | 'released' | 'cancelled'
  end_date: string | null
  cancelled_at: string | null
  created_by: string
  created_at: string
}

export interface IpamAssignmentHistoryFilters {
  customer_id?: number
  root_prefix_id?: number
  subnet_id?: number
  status?: 'active' | 'released' | 'cancelled'
  assignment_kind?: 'assignment' | 'sub-allocation'
  search?: string
  start_date_from?: string
  start_date_to?: string
  end_date_from?: string
  end_date_to?: string
}

export interface IpamImportPreview {
  batch_id: number
  file_name: string
  row_count: number
  error_count: number
  rows: Array<{
    row_number: number
    cidr: string | null
    name: string | null
    valid: boolean
    errors: string[]
  }>
  errors: string[]
}

export interface IpamImportBatch {
  id: number
  file_name: string
  status: 'previewed' | 'committed' | 'undone' | 'failed'
  row_count: number
  error_count: number
  created_by: string
  created_at: string
  committed_at: string | null
  undone_at: string | null
}

export interface IpamOperationPreview {
  operation: string
  preview: boolean
  parent_prefix_id: number | null
  prefix_ids: number[]
  cidrs: string[]
  warnings: string[]
}

export interface IpamBlockReport {
  prefix_id: number
  cidr: string
  name: string
  source_type: string | null
  provider: string | null
  total_addresses: string
  used_addresses: string
  reserved_addresses: string
  free_addresses: string
  largest_free_prefix: string | null
  child_counts_by_prefix: Record<string, number>
  recipients: IpamAssignment[]
}

export interface IpamSearchResult {
  address: string
  prefix: IpamPrefix
  current_assignment: IpamAssignment | null
  assignment_history: IpamAssignment[]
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
  status: Exclude<IpamPrefix['status'], 'released'>
  source: Exclude<IpamPrefix['source'], 'iana'>
  source_reference?: string | null
  allocation_date?: string | null
  expiry_date?: string | null
  quarantine_until?: string | null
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

export function fetchIpamCustomers(activeOnly = false): Promise<IpamCustomer[]> {
  const suffix = activeOnly ? '?active_only=true' : ''
  return request(`/api/ipam/customers${suffix}`)
}

export function saveIpamCustomer(
  input: IpamCustomerInput,
  customerId?: number,
): Promise<IpamCustomer> {
  return request(`/api/ipam/customers${customerId ? `/${String(customerId)}` : ''}`, {
    method: customerId ? 'PUT' : 'POST',
    body: JSON.stringify(input),
  })
}

export function fetchIpamRegistryBlocks(): Promise<IpamRegistryBlock[]> {
  return request('/api/ipam/registry-blocks')
}

export function saveIpamRegistryBlock(
  prefixId: number,
  input: Omit<
    IpamRegistryBlock,
    'id' | 'prefix_id' | 'cidr' | 'prefix_name' | 'created_at' | 'updated_at'
  >,
): Promise<IpamRegistryBlock> {
  return request(`/api/ipam/prefixes/${String(prefixId)}/registry`, {
    method: 'PUT',
    body: JSON.stringify(input),
  })
}

export function exportIpamApnicRegistry(): Promise<Blob> {
  return requestBlob('/api/ipam/registry-blocks/export/apnic.pdf')
}

export function fetchIpamAssignments(prefixId: number): Promise<IpamAssignment[]> {
  return request(`/api/ipam/prefixes/${String(prefixId)}/assignments`)
}

export function fetchIpamAssignmentHistory(
  filters: IpamAssignmentHistoryFilters,
): Promise<IpamAssignment[]> {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== '') params.set(key, String(value))
  }
  const query = params.toString()
  return request(`/api/ipam/assignments${query ? `?${query}` : ''}`)
}

export function assignIpamPrefix(
  prefixId: number,
  input: {
    customer_id: number
    target_id: number | null
    assignment_kind: IpamAssignment['assignment_kind']
    order_reference: string | null
    start_date: string
    notes: string | null
  },
): Promise<IpamAssignment> {
  return request(`/api/ipam/prefixes/${String(prefixId)}/assignments`, {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function releaseIpamPrefix(prefixId: number, endDate: string): Promise<IpamPrefix> {
  return request(`/api/ipam/prefixes/${String(prefixId)}/release`, {
    method: 'POST',
    body: JSON.stringify({ end_date: endDate }),
  })
}

export function previewIpamImport(
  file: File,
  mapping: Record<string, string>,
): Promise<IpamImportPreview> {
  const form = new FormData()
  form.set('file', file)
  form.set('mapping', JSON.stringify({ columns: mapping }))
  return request('/api/ipam/imports/preview', { method: 'POST', body: form })
}

export function commitIpamImport(batchId: number, skipRows: number[] = []): Promise<unknown> {
  return request(`/api/ipam/imports/${String(batchId)}/commit`, {
    method: 'POST',
    body: JSON.stringify({ skip_rows: skipRows }),
  })
}

export function fetchIpamImportBatches(): Promise<IpamImportBatch[]> {
  return request('/api/ipam/imports?limit=100')
}

export function undoIpamImport(batchId: number): Promise<IpamImportBatch> {
  return request(`/api/ipam/imports/${String(batchId)}/undo`, { method: 'POST' })
}

export function previewIpamSplit(
  prefixId: number,
  input: { new_prefix: number; count: number; name_prefix: string },
  preview = true,
): Promise<IpamOperationPreview | IpamPrefix[]> {
  return request(`/api/ipam/prefixes/${String(prefixId)}/split?dry_run=${String(preview)}`, {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function previewIpamResize(
  prefixId: number,
  newPrefix: number,
  preview = true,
): Promise<IpamOperationPreview | IpamPrefix> {
  return request(`/api/ipam/prefixes/${String(prefixId)}/resize?dry_run=${String(preview)}`, {
    method: 'POST',
    body: JSON.stringify({ new_prefix: newPrefix }),
  })
}

export function previewIpamMerge(
  prefixIds: number[],
  name: string,
  preview = true,
): Promise<IpamOperationPreview | IpamPrefix> {
  return request(`/api/ipam/prefixes/merge?dry_run=${String(preview)}`, {
    method: 'POST',
    body: JSON.stringify({ prefix_ids: prefixIds, name }),
  })
}

export function summarizeIpamRoutes(
  prefixIds: number[],
): Promise<{ selected_prefixes: number; routes: string[] }> {
  return request('/api/ipam/routes/summarize', {
    method: 'POST',
    body: JSON.stringify({ prefix_ids: prefixIds }),
  })
}

export function searchIpamAddress(address: string): Promise<IpamSearchResult> {
  return request(`/api/ipam/search?ip=${encodeURIComponent(address)}`)
}

export function fetchIpamBlockReports(): Promise<IpamBlockReport[]> {
  return request('/api/ipam/reports/blocks')
}

export function exportIpamReport(reportName: string): Promise<Blob> {
  return requestBlob(`/api/ipam/reports/${encodeURIComponent(reportName)}/export?file_format=pdf`)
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
  return requestBlob(`/api/ipam/prefixes/${String(prefixId)}/reservations.pdf`)
}
