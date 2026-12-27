/** Alert rule and incident endpoints. */

import { request } from './api'
import type {
  AlertChannel,
  AlertProvider,
  AlertRoute,
  AlertRule,
  DeliveryHealth,
  Incident,
  IncidentState,
  Severity,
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
