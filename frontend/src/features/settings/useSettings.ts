import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { changePassword, fetchSettings, saveSettings } from '@/services/monitoring'
import type { Settings } from '@/types/monitoring'

export const SETTINGS_QUERY_KEY = ['settings'] as const

export function useSettings() {
  return useQuery<Settings>({
    queryKey: SETTINGS_QUERY_KEY,
    queryFn: fetchSettings,
    // The dashboard reads the warning thresholds from here on every render of the cards.
    staleTime: 60_000,
  })
}

export function useSaveSettings() {
  const queryClient = useQueryClient()

  return useMutation({
    mutationFn: saveSettings,
    onSuccess: (saved) => {
      queryClient.setQueryData(SETTINGS_QUERY_KEY, saved)
      void queryClient.invalidateQueries({ queryKey: ['tools-lookup-status'] })
    },
  })
}

export function useChangePassword() {
  return useMutation({
    mutationFn: ({
      currentPassword,
      newPassword,
    }: {
      currentPassword: string
      newPassword: string
    }) => changePassword(currentPassword, newPassword),
  })
}
