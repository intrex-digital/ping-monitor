import { useQuery } from '@tanstack/react-query'

import { fetchIncidents, fetchRules } from '@/services/alerts'
import type { IncidentState, Severity } from '@/types/alert'

export const INCIDENTS_QUERY_KEY = ['incidents'] as const

export function useIncidents(options?: {
  state?: IncidentState
  severity?: Severity
  targetId?: number
  limit?: number
}) {
  return useQuery({
    queryKey: ['incidents', options ?? {}],
    queryFn: () => fetchIncidents(options),
  })
}

export function useAlertRules() {
  return useQuery({ queryKey: ['alert-rules'], queryFn: fetchRules })
}
