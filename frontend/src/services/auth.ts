/** Asking who is signed in, signing in and signing out. */

import { request } from './api'

export interface Session {
  readonly username: string
  readonly role?: 'admin' | 'operator' | 'viewer'
}

export function fetchSession(): Promise<Session> {
  return request<Session>('/api/auth/session')
}

export function login(password: string, username?: string, totpCode?: string): Promise<Session> {
  const body: Record<string, string> = { password }
  if (username) body.username = username
  if (totpCode) body.totp_code = totpCode
  return request<Session>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function logout(): Promise<void> {
  return request<void>('/api/auth/logout', { method: 'POST' })
}
