/**
 * The single place that talks HTTP.
 *
 * Components never call `fetch` themselves: they go through `services/`, which is what RULES.md
 * requires and what keeps the credentials and error handling in one place.
 */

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
  const response = await fetch(path, {
    credentials: 'same-origin',
    ...init,
    headers: { 'Content-Type': 'application/json', ...(init.headers ?? {}) },
  })

  if (response.status === 204) {
    return undefined as T
  }

  const body = await response.json().catch(() => null)

  if (!response.ok) {
    throw new ApiError(
      response.status,
      messageFrom(body) ?? `The server answered with ${String(response.status)}`,
    )
  }

  return body as T
}
