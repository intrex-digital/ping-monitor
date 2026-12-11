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
})
