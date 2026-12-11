/** Asking who is signed in, signing in and signing out. */

import { request } from './api'

export interface Session {
  readonly username: string
}

export function fetchSession(): Promise<Session> {
  return request<Session>('/api/auth/session')
}

export function login(password: string): Promise<Session> {
  return request<Session>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify({ password }),
  })
}

export function logout(): Promise<void> {
  return request<void>('/api/auth/logout', { method: 'POST' })
}
