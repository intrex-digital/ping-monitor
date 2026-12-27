import { request, requestBlob } from './api'

export type ApiScope = 'read' | 'targets:write' | 'alerts:write' | 'metrics:read' | 'export'

export interface ApiToken {
  id: number
  name: string
  prefix: string
  scopes: ApiScope[]
  enabled: boolean
  expires_at: string | null
  last_used_at: string | null
  revoked_at: string | null
  created_at: string
  token?: string
}

export function fetchApiTokens(): Promise<ApiToken[]> {
  return request('/api/phase10/tokens')
}

export function createApiToken(input: {
  name: string
  scopes: ApiScope[]
  expires_at: string | null
}): Promise<ApiToken> {
  return request('/api/phase10/tokens', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function revokeApiToken(id: number): Promise<void> {
  return request(`/api/phase10/tokens/${String(id)}/revoke`, { method: 'POST' })
}

export function rotateApiToken(id: number): Promise<ApiToken> {
  return request(`/api/phase10/tokens/${String(id)}/rotate`, { method: 'POST' })
}

export function exportByToken(scope: string, token: string): Promise<Blob> {
  return requestBlob(`/api/exports?scope=${encodeURIComponent(scope)}`, {
    headers: { Authorization: `Bearer ${token}` },
  })
}
