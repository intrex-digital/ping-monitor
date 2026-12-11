import { useMutation, useQueryClient } from '@tanstack/react-query'

import { previewImport, runImport } from '@/services/hosts'

import { HOSTS_QUERY_KEY } from '../hosts/useHosts'

export function usePreviewImport() {
  return useMutation({ mutationFn: previewImport })
}

export function useRunImport() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: runImport,
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: HOSTS_QUERY_KEY })
    },
  })
}
