import { request } from './api'
import type {
  ServiceCheck,
  ServiceCheckInput,
  ServiceCheckResult,
  ServiceCheckRollup,
} from '@/types/serviceCheck'

export function fetchServiceChecks(targetId: number): Promise<ServiceCheck[]> {
  return request<ServiceCheck[]>(`/api/service-checks?target_id=${String(targetId)}`)
}

export function createServiceCheck(input: ServiceCheckInput): Promise<ServiceCheck> {
  return request<ServiceCheck>('/api/service-checks', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function updateServiceCheck(
  id: number,
  input: Partial<Pick<ServiceCheckInput, 'name' | 'config' | 'interval_seconds' | 'enabled'>>,
): Promise<ServiceCheck> {
  return request<ServiceCheck>(`/api/service-checks/${String(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  })
}

export function deleteServiceCheck(id: number): Promise<void> {
  return request<void>(`/api/service-checks/${String(id)}`, { method: 'DELETE' })
}

export function fetchServiceCheckResults(id: number): Promise<ServiceCheckResult[]> {
  return request<ServiceCheckResult[]>(`/api/service-checks/${String(id)}/results?limit=1`)
}

export function fetchServiceCheckRollups(id: number): Promise<ServiceCheckRollup[]> {
  return request<ServiceCheckRollup[]>(`/api/service-checks/${String(id)}/rollups?hours=24`)
}

export function runServiceCheck(id: number): Promise<ServiceCheckResult> {
  return request<ServiceCheckResult>(`/api/service-checks/${String(id)}/run`, {
    method: 'POST',
  })
}
