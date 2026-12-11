import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { describe, expect, it } from 'vitest'

import { UNAUTHORIZED_EVENT } from '@/services/sessionEvents'

import { SessionExpiryGuard } from './SessionExpiryGuard'

function renderGuard() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })

  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/hosts']}>
        <SessionExpiryGuard />
        <Routes>
          <Route path="/hosts" element={<p>hosts screen</p>} />
          <Route path="/login" element={<p>login screen</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('SessionExpiryGuard', () => {
  it('sends the visitor to the login page when the session ends', async () => {
    renderGuard()
    expect(screen.getByText('hosts screen')).toBeInTheDocument()

    act(() => {
      window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
    })

    expect(await screen.findByText('login screen')).toBeInTheDocument()
  })
})
