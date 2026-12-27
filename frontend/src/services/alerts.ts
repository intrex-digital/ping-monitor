/** Alert rule and incident endpoints. */

import { request } from './api'
import type {
  AlertChannel,
  AlertRuleInput,
  AlertProvider,
  AlertRoute,
  AlertRule,
  DeliveryHealth,
  Incident,
  IncidentState,
  MaintenanceWindow,
  MaintenanceWindowInput,
  OperationalHealth,
  RuleTestResult,
  Severity,
  TargetDependency,
} from '@/types/alert'

export function fetchIncidents(options?: {
  state?: IncidentState
  severity?: Severity
  targetId?: number
  limit?: number
}): Promise<Incident[]> {
  const query = new URLSearchParams()
  if (options?.state !== undefined) query.set('state', options.state)
  if (options?.severity !== undefined) query.set('severity', options.severity)
  if (options?.targetId !== undefined) query.set('target_id', String(options.targetId))
  query.set('limit', String(options?.limit ?? 200))
  return request<Incident[]>(`/api/alerts/incidents?${query.toString()}`)
}

export function fetchRules(): Promise<AlertRule[]> {
  return request<AlertRule[]>('/api/alerts/rules')
}

export function createAlertRule(input: AlertRuleInput): Promise<AlertRule> {
  return request<AlertRule>('/api/alerts/rules', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function updateAlertRule(id: number, input: Partial<AlertRuleInput>): Promise<AlertRule> {
  return request<AlertRule>(`/api/alerts/rules/${String(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  })
}

export function copyAlertRule(id: number): Promise<AlertRule> {
  return request<AlertRule>(`/api/alerts/rules/${String(id)}/copy`, {
    method: 'POST',
    body: JSON.stringify({}),
  })
}

export function deleteAlertRule(id: number): Promise<void> {
  return request<void>(`/api/alerts/rules/${String(id)}`, { method: 'DELETE' })
}

export function testAlertRule(id: number, targetId: number): Promise<RuleTestResult> {
  return request<RuleTestResult>(`/api/alerts/rules/${String(id)}/test`, {
    method: 'POST',
    body: JSON.stringify({ target_id: targetId }),
  })
}

export function fetchMaintenanceWindows(): Promise<MaintenanceWindow[]> {
  return request<MaintenanceWindow[]>('/api/alerts/maintenance')
}

export function createMaintenanceWindow(input: MaintenanceWindowInput): Promise<MaintenanceWindow> {
  return request<MaintenanceWindow>('/api/alerts/maintenance', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function updateMaintenanceWindow(
  id: number,
  input: MaintenanceWindowInput,
): Promise<MaintenanceWindow> {
  return request<MaintenanceWindow>(`/api/alerts/maintenance/${String(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  })
}

export function deleteMaintenanceWindow(id: number): Promise<void> {
  return request<void>(`/api/alerts/maintenance/${String(id)}`, { method: 'DELETE' })
}

export function fetchTargetDependencies(targetId: number): Promise<TargetDependency[]> {
  return request<TargetDependency[]>(`/api/alerts/dependencies?target_id=${String(targetId)}`)
}

export function addTargetDependency(
  targetId: number,
  dependsOnTargetId: number,
): Promise<TargetDependency> {
  return request<TargetDependency>('/api/alerts/dependencies', {
    method: 'POST',
    body: JSON.stringify({
      target_id: targetId,
      depends_on_target_id: dependsOnTargetId,
    }),
  })
}

export function deleteTargetDependency(targetId: number, dependsOnTargetId: number): Promise<void> {
  return request<void>(
    `/api/alerts/dependencies/${String(targetId)}/${String(dependsOnTargetId)}`,
    { method: 'DELETE' },
  )
}

export function fetchOperationalHealth(): Promise<OperationalHealth> {
  return request<OperationalHealth>('/api/operational')
}

export interface Acknowledgement {
  readonly id: number
  readonly acknowledged_at: string
  readonly acknowledged_by: string
}

export function acknowledgeIncident(id: number): Promise<Acknowledgement> {
  return request<Acknowledgement>(`/api/alerts/incidents/${String(id)}/ack`, {
    method: 'POST',
  })
}

export function fetchAlertChannels(): Promise<AlertChannel[]> {
  return request<AlertChannel[]>('/api/alerts/channels')
}

export function saveAlertChannel(
  route: AlertRoute,
  channel: {
    name: string
    provider: AlertProvider
    config: Record<string, unknown>
    enabled: boolean
    quiet_start: string | null
    quiet_end: string | null
    timezone: string
  },
): Promise<AlertChannel> {
  return request<AlertChannel>(`/api/alerts/channels/${route}`, {
    method: 'PUT',
    body: JSON.stringify(channel),
  })
}

export function deleteAlertChannel(route: AlertRoute): Promise<void> {
  return request<void>(`/api/alerts/channels/${route}`, { method: 'DELETE' })
}

export function testAlertChannel(route: AlertRoute): Promise<{ status: 'sent' }> {
  return request<{ status: 'sent' }>(`/api/alerts/channels/${route}/test`, { method: 'POST' })
}

export function fetchDeliveryHealth(): Promise<DeliveryHealth> {
  return request<DeliveryHealth>('/api/alerts/delivery-health')
}
