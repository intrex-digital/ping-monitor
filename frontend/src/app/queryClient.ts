import { QueryClient } from '@tanstack/react-query'

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      // A monitoring dashboard is watched, not tabbed away from, so refetching on focus adds
      // nothing and only produces surprise requests.
      refetchOnWindowFocus: false,
    },
  },
})
