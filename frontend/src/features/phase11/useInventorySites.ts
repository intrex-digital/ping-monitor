import { useQuery } from '@tanstack/react-query'

import { fetchSites } from '@/services/inventory'

export function useInventorySites() {
  return useQuery({
    queryKey: ['inventory-sites'],
    queryFn: fetchSites,
  })
}
