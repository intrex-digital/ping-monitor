import { render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { App } from './App'

describe('App', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('sends a visitor with no session to the login page', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async () => new Response(JSON.stringify({ detail: 'sign in first' }), { status: 401 })),
    )

    render(<App />)

    expect(await screen.findByLabelText('Password')).toBeInTheDocument()
  })
})
