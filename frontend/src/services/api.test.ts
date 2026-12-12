import { afterEach, describe, expect, it, vi } from 'vitest'

import { ApiError, request } from './api'
import { UNAUTHORIZED_EVENT } from './sessionEvents'

function respond(status: number, body: unknown = { detail: 'nope' }) {
  return {
    status,
    ok: status >= 200 && status < 300,
    json: async () => body,
  } as unknown as Response
}

describe('request', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('announces an expired session once', async () => {
    const listener = vi.fn()
    window.addEventListener(UNAUTHORIZED_EVENT, listener)
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond(401)))

    await expect(request('/api/hosts')).rejects.toBeInstanceOf(ApiError)

    expect(listener).toHaveBeenCalledTimes(1)
    window.removeEventListener(UNAUTHORIZED_EVENT, listener)
  })

  it('does not treat a wrong password as an expired session', async () => {
    const listener = vi.fn()
    window.addEventListener(UNAUTHORIZED_EVENT, listener)
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond(401, { detail: 'wrong' })))

    await expect(request('/api/auth/login', { method: 'POST' })).rejects.toThrow('wrong')

    expect(listener).not.toHaveBeenCalled()
    window.removeEventListener(UNAUTHORIZED_EVENT, listener)
  })

  it('returns the parsed body of a good response', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond(200, { status: 'ok' })))

    await expect(request('/api/health')).resolves.toEqual({ status: 'ok' })
  })

  it('carries a server error message through', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(respond(409, { detail: 'already there' })))

    await expect(request('/api/hosts')).rejects.toThrow('already there')
  })

  it('does not force a JSON content type onto a FormData upload', async () => {
    const fetchMock = vi.fn().mockResolvedValue(respond(200, { rows: [] }))
    vi.stubGlobal('fetch', fetchMock)
    const body = new FormData()
    body.append('file', new File(['name,address\nhost,10.0.0.1\n'], 'hosts.csv'))

    await request('/api/hosts/import/preview', { method: 'POST', body })

    const headers = fetchMock.mock.calls[0]?.[1]?.headers as Headers
    expect(headers.has('Content-Type')).toBe(false)
  })

  it('still sets JSON for a normal request body', async () => {
    const fetchMock = vi.fn().mockResolvedValue(respond(200, { ok: true }))
    vi.stubGlobal('fetch', fetchMock)

    await request('/api/hosts', { method: 'POST', body: JSON.stringify({ name: 'x' }) })

    const headers = fetchMock.mock.calls[0]?.[1]?.headers as Headers
    expect(headers.get('Content-Type')).toBe('application/json')
  })
})
