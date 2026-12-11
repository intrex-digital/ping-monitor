import { useQuery } from '@tanstack/react-query'

import { fetchSession, type Session } from '@/services/auth'

export const SESSION_QUERY_KEY = ['session'] as const

/** The current session, which every protected screen depends on. */
export function useSession() {
  return useQuery<Session>({
    queryKey: SESSION_QUERY_KEY,
    queryFn: fetchSession,
    // A 401 is a normal answer here, not a transient failure, so there is nothing to retry.
    retry: false,
    staleTime: 60_000,
  })
}
