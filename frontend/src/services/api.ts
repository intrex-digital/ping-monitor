/**
 * The single place that talks HTTP.
 *
 * Components never call `fetch` themselves: they go through `services/`, which is what RULES.md
 * requires and what keeps the credentials and error handling in one place.
 */

import { notifyUnauthorized } from './sessionEvents'

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

function messageFrom(body: unknown): string | null {
  if (typeof body !== 'object' || body === null) {
    return null
  }

  const detail = (body as { detail?: unknown }).detail

  if (typeof detail === 'string') {
    return detail
  }

  // FastAPI reports request validation as a list of problems.
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: unknown }
    if (typeof first?.msg === 'string') {
      return first.msg
    }
  }

  return null
}

export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  // A FormData body must go out with the browser-generated multipart boundary, not our JSON
  // content type. Sending application/json here makes FastAPI report the file field as missing.
  const headers = new Headers(init.headers)
  if (!(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }

  const response = await fetch(path, {
    credentials: 'same-origin',
    ...init,
    headers,
  })

  if (response.status === 204) {
    return undefined as T
  }

  const body = await response.json().catch(() => null)

  if (!response.ok) {
    // A wrong password is a normal 401 with a message to show; any other 401 means the session
    // expired, which is a different problem and is handled once, by the session guard.
    if (response.status === 401 && !path.startsWith('/api/auth/login')) {
      notifyUnauthorized()
    }

    throw new ApiError(
      response.status,
      messageFrom(body) ?? `The server answered with ${String(response.status)}`,
    )
  }

  return body as T
}

export async function requestBlob(path: string, init: RequestInit = {}): Promise<Blob> {
  const headers = new Headers(init.headers)
  if (!(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch(path, {
    credentials: 'same-origin',
    ...init,
    headers,
  })
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as unknown
    if (response.status === 401 && !path.startsWith('/api/auth/login')) {
      notifyUnauthorized()
    }
    throw new ApiError(
      response.status,
      messageFrom(body) ?? `The server answered with ${String(response.status)}`,
    )
  }
  return response.blob()
}
