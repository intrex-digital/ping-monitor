import { useQuery } from '@tanstack/react-query'

import { fetchEvents, fetchStatistics } from '@/services/monitoring'
import type { EventFilters } from '@/services/monitoring'
import type { StatisticsRange } from '@/types/monitoring'

export function useStatistics(hostId: number, range: StatisticsRange) {
  return useQuery({
    queryKey: ['statistics', hostId, range],
    queryFn: () => fetchStatistics(hostId, range),
  })
}

export function useEvents(filters: EventFilters) {
  return useQuery({
    queryKey: ['events', filters],
    queryFn: () => fetchEvents(filters),
  })
}
