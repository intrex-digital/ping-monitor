/** Asking who is signed in, signing in and signing out. */

import { request } from './api'

export interface Session {
  readonly username: string
  readonly role?: 'admin' | 'operator' | 'viewer'
}

export interface TwoFactorRequired {
  readonly requires_two_factor: true
}

export type LoginResult = Session | TwoFactorRequired

export function fetchSession(): Promise<Session> {
  return request<Session>('/api/auth/session')
}

export function login(username: string, password: string, totpCode?: string): Promise<LoginResult> {
  const body: Record<string, string> = { username, password }
  if (totpCode) body.totp_code = totpCode
  return request<LoginResult>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify(body),
  })
}

export function logout(): Promise<void> {
  return request<void>('/api/auth/logout', { method: 'POST' })
}
