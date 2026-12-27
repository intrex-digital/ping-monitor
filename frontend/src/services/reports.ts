import { request, requestBlob } from './api'

export type ReportScope = 'all' | 'target' | 'group' | 'site'
export type ReportFormat = 'csv' | 'pdf' | 'xlsx'

export interface SlaQuery {
  scope_type: ReportScope
  scope_id: number | null
  start_at: string
  end_at: string
  sla_target_pct: number
}

export interface SlaTargetRow {
  target_id: number
  target_name: string
  host_or_ip: string
  site: string | null
  groups: string[]
  sent_count: number
  ok_count: number
  failed_count: number
  excluded_count: number
  availability_pct: number | null
  sla_target_pct: number
  meets_sla: boolean | null
  estimated_downtime_seconds: number
  incident_count: number
  critical_incident_count: number
}

export interface SlaReport {
  scope_name: string
  start_at: string
  end_at: string
  sla_target_pct: number
  availability_pct: number | null
  meets_sla: boolean | null
  sent_count: number
  ok_count: number
  failed_count: number
  excluded_count: number
  excluded_seconds: number
  estimated_downtime_seconds: number
  incident_count: number
  critical_incident_count: number
  targets: SlaTargetRow[]
}

export interface ReportSchedule {
  id: number
  name: string
  cadence: 'daily' | 'weekly' | 'monthly'
  period: '24h' | '7d' | '30d' | '90d' | '365d' | 'calendar_month'
  scope_type: ReportScope
  scope_id: number | null
  sla_target_pct: number
  channels: Array<'email' | 'chat' | 'page'>
  timezone: string
  delivery_time: string
  weekday: number | null
  day_of_month: number | null
  enabled: boolean
  next_run_at: string | null
}

export type ReportScheduleInput = Omit<ReportSchedule, 'id' | 'next_run_at'>

export function createSlaReport(query: SlaQuery): Promise<SlaReport> {
  return request('/api/reports/sla', { method: 'POST', body: JSON.stringify(query) })
}

export async function exportSlaReport(query: SlaQuery, format: ReportFormat): Promise<Blob> {
  return requestBlob(`/api/reports/sla/export?format=${format}`, {
    method: 'POST',
    body: JSON.stringify(query),
  })
}

export function fetchReportSchedules(): Promise<ReportSchedule[]> {
  return request('/api/reports/schedules')
}

export function createReportSchedule(input: ReportScheduleInput): Promise<ReportSchedule> {
  return request('/api/reports/schedules', { method: 'POST', body: JSON.stringify(input) })
}

export function updateReportSchedule(id: number, enabled: boolean): Promise<ReportSchedule> {
  return request(`/api/reports/schedules/${String(id)}`, {
    method: 'PATCH',
    body: JSON.stringify({ enabled }),
  })
}

export function deleteReportSchedule(id: number): Promise<void> {
  return request(`/api/reports/schedules/${String(id)}`, { method: 'DELETE' })
}
