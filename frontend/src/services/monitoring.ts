/** Statistics, the up and down log, and the settings. */

import { request } from './api'
import type {
  EngineStatus,
  HostStatistics,
  LogEvent,
  Settings,
  StatisticsRange,
  UpdateApplyResponse,
  UpdateCheckResponse,
} from '@/types/monitoring'

export function fetchStatistics(hostId: number, range: StatisticsRange): Promise<HostStatistics> {
  return request<HostStatistics>(
    `/api/hosts/${String(hostId)}/statistics?range=${encodeURIComponent(range)}`,
  )
}

export interface EventFilters {
  hostId?: number
  state?: 'open' | 'closed'
  /** ISO timestamp; only events that started at or after it. */
  start?: string
  limit?: number
}

export function fetchEvents(filters: EventFilters = {}): Promise<LogEvent[]> {
  const query = new URLSearchParams()

  if (filters.hostId !== undefined) query.set('host_id', String(filters.hostId))
  if (filters.state !== undefined) query.set('state', filters.state)
  if (filters.start !== undefined) query.set('start', filters.start)
  if (filters.limit !== undefined) query.set('limit', String(filters.limit))

  const suffix = query.size > 0 ? `?${query.toString()}` : ''
  return request<LogEvent[]>(`/api/events${suffix}`)
}

export function fetchSettings(): Promise<Settings> {
  return request<Settings>('/api/settings')
}

export function saveSettings(settings: Settings): Promise<Settings> {
  return request<Settings>('/api/settings', {
    method: 'PUT',
    body: JSON.stringify(settings),
  })
}

export function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  return request<void>('/api/settings/password', {
    method: 'POST',
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  })
}

export function fetchMonitoringStatus(): Promise<EngineStatus> {
  return request<EngineStatus>('/api/monitoring/status')
}

export function startMonitoring(): Promise<EngineStatus> {
  return request<EngineStatus>('/api/monitoring/start', { method: 'POST' })
}

export function stopMonitoring(): Promise<EngineStatus> {
  return request<EngineStatus>('/api/monitoring/stop', { method: 'POST' })
}

export function checkForUpdates(): Promise<UpdateCheckResponse> {
  return request<UpdateCheckResponse>('/api/system/update')
}

export function applySystemUpdate(): Promise<UpdateApplyResponse> {
  return request<UpdateApplyResponse>('/api/system/update/apply', { method: 'POST' })
}
