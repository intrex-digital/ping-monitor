import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  createHost,
  deleteHost,
  fetchHosts,
  resetAllStats,
  resetHostStats,
  updateHost,
} from '@/services/hosts'
import type { Host, HostInput } from '@/types/host'

export const HOSTS_QUERY_KEY = ['hosts'] as const

/** The host list, which the dashboard and the hosts screen share. */
export function useHosts() {
  return useQuery<Host[]>({
    queryKey: HOSTS_QUERY_KEY,
    queryFn: fetchHosts,
  })
}

export function useCreateHost() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: createHost,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: HOSTS_QUERY_KEY })
    },
  })
}

export function useUpdateHost() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: ({ id, input }: { id: number; input: Partial<HostInput> }) => updateHost(id, input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: HOSTS_QUERY_KEY })
    },
  })
}

export function useDeleteHost() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: deleteHost,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: HOSTS_QUERY_KEY })
    },
  })
}

export function useResetHostStats() {
  return useMutation({ mutationFn: resetHostStats })
}

export function useResetAllStats() {
  return useMutation({ mutationFn: resetAllStats })
}
