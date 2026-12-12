import { request } from './api'
import type { PublicSnapshot } from '@/types/publicStatus'

/** The public page needs no session; this is the one endpoint that answers without one. */
export function fetchPublicStatus(): Promise<PublicSnapshot> {
  return request<PublicSnapshot>('/api/view')
}
