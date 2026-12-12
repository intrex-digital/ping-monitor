import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  createTarget,
  deleteTarget,
  fetchTarget,
  fetchTargetSamples,
  fetchTargetSeries,
  fetchTargets,
  updateTarget,
} from '@/services/targets'
import type { TargetInput } from '@/types/target'

export const TARGETS_QUERY_KEY = ['targets'] as const

export function useTargets() {
  return useQuery({
    queryKey: TARGETS_QUERY_KEY,
    queryFn: fetchTargets,
    refetchInterval: 10_000,
  })
}

export function useTarget(id: number) {
  return useQuery({
    queryKey: ['target', id],
    queryFn: () => fetchTarget(id),
    enabled: Number.isFinite(id),
  })
}

export function useTargetSamples(id: number, limit = 200) {
  return useQuery({
    queryKey: ['target-samples', id, limit],
    queryFn: () => fetchTargetSamples(id, limit),
  })
}

export function useTargetSeries(id: number, range: string, step?: string) {
  return useQuery({
    queryKey: ['target-series', id, range, step],
    queryFn: () => fetchTargetSeries(id, range, step),
  })
}

export function useCreateTarget() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: createTarget,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: TARGETS_QUERY_KEY })
    },
  })
}

export function useUpdateTarget() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, input }: { id: number; input: Partial<TargetInput> }) =>
      updateTarget(id, input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: TARGETS_QUERY_KEY })
    },
  })
}

export function useDeleteTarget() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: deleteTarget,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: TARGETS_QUERY_KEY })
    },
  })
}
