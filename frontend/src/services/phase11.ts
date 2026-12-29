import { request } from './api'

export interface ManagedUser {
  id: number
  username: string
  role: 'admin' | 'operator' | 'viewer'
  enabled: boolean
  totp_enabled: boolean
  directory_subject: string | null
  failed_attempts: number
  locked_until: string | null
  site_ids: number[]
  created_at: string
}

export interface DirectoryConfig {
  enabled: boolean
  kind: 'ldap' | 'ad'
  server: string | null
  base_dn: string | null
  bind_user: string | null
  allowed_group: string | null
  user_filter: string
}

export interface UserUpdateInput {
  password?: string
  role?: ManagedUser['role']
  enabled?: boolean
  site_ids?: number[]
}

export interface TotpSetup {
  secret: string
  provisioning_uri: string
}

export function fetchUsers(): Promise<ManagedUser[]> {
  return request('/api/phase11/users')
}

export function createUser(input: {
  username: string
  password: string
  role: 'admin' | 'operator' | 'viewer'
  enabled: boolean
  site_ids: number[]
}): Promise<ManagedUser> {
  return request('/api/phase11/users', {
    method: 'POST',
    body: JSON.stringify(input),
  })
}

export function updateUser(id: number, input: UserUpdateInput): Promise<ManagedUser> {
  return request(`/api/phase11/users/${String(id)}`, {
    method: 'PATCH',
    body: JSON.stringify(input),
  })
}

export function deleteUser(id: number): Promise<void> {
  return request(`/api/phase11/users/${String(id)}`, { method: 'DELETE' })
}

export function setupUserTotp(id: number): Promise<TotpSetup> {
  return request(`/api/phase11/users/${String(id)}/totp/setup`, { method: 'POST' })
}

export function verifyUserTotp(id: number, code: string): Promise<{ enabled: boolean }> {
  return request(`/api/phase11/users/${String(id)}/totp/verify`, {
    method: 'POST',
    body: JSON.stringify({ code }),
  })
}

export function disableUserTotp(id: number): Promise<void> {
  return request(`/api/phase11/users/${String(id)}/totp/disable`, { method: 'POST' })
}

export function fetchDirectoryConfig(): Promise<DirectoryConfig> {
  return request('/api/phase11/directory')
}

export function saveDirectoryConfig(
  input: DirectoryConfig & {
    bind_password?: string
  },
): Promise<DirectoryConfig> {
  return request('/api/phase11/directory', {
    method: 'PUT',
    body: JSON.stringify(input),
  })
}
