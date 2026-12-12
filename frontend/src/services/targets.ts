/** The version 2 target endpoints. */

import { request } from './api'
import type {
  SeriesPoint,
  Target,
  TargetInput,
  TargetSample,
  TargetSeries,
  TargetSummary,
} from '@/types/target'

export function fetchTargets(): Promise<TargetSummary[]> {
  return request<TargetSummary[]>('/api/targets')
}

export function fetchTarget(id: number): Promise<TargetSummary> {
  return request<TargetSummary>(`/api/targets/${String(id)}`)
}

export function createTarget(input: TargetInput): Promise<Target> {
  return request<Target>('/api/targets', { method: 'POST', body: JSON.stringify(input) })
}

export function updateTarget(id: number, input: Partial<TargetInput>): Promise<Target> {
  return request<Target>(`/api/targets/${String(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  })
}

export function deleteTarget(id: number): Promise<void> {
  return request<void>(`/api/targets/${String(id)}`, { method: 'DELETE' })
}

export function fetchTargetSamples(id: number, limit = 200): Promise<TargetSample[]> {
  return request<TargetSample[]>(`/api/targets/${String(id)}/samples?limit=${String(limit)}`)
}

export function fetchTargetSeries(id: number, range: string, step?: string): Promise<TargetSeries> {
  const query = new URLSearchParams({ range })
  if (step !== undefined) {
    query.set('step', step)
  }
  return request<TargetSeries>(`/api/targets/${String(id)}/series?${query.toString()}`)
}

export type { SeriesPoint }
