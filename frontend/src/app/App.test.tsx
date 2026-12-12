import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { App } from './App'

describe('App', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('opens the public status page for a visitor with no session', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input)
        if (url.includes('/api/view')) {
          return new Response(JSON.stringify({ at: '2026-12-12T10:30:00Z', hosts: [] }), {
            status: 200,
          })
        }
        return new Response(JSON.stringify({ detail: 'sign in first' }), { status: 401 })
      }),
    )

    render(<App />)

    expect(await screen.findByRole('heading', { name: 'Public status' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go to Console' })).toBeInTheDocument()
    expect(screen.queryByLabelText('Password')).not.toBeInTheDocument()
  })
})
