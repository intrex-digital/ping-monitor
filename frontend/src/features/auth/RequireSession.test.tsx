import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/services/api'

import { RequireSession } from './RequireSession'

const fetchSessionMock = vi.hoisted(() => vi.fn())

vi.mock('@/services/auth', () => ({
  fetchSession: fetchSessionMock,
  login: vi.fn(),
  logout: vi.fn(),
}))

function renderProtected() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })

  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/hosts']}>
        <Routes>
          <Route
            path="/hosts"
            element={
              <RequireSession>
                <p>hosts page</p>
              </RequireSession>
            }
          />
          <Route path="/login" element={<p>login page</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('RequireSession', () => {
  beforeEach(() => {
    fetchSessionMock.mockReset()
  })

  it('shows the protected content when there is a session', async () => {
    fetchSessionMock.mockResolvedValue({ username: 'admin' })

    renderProtected()

    expect(await screen.findByText('hosts page')).toBeInTheDocument()
  })

  it('sends a visitor without a session to the login page', async () => {
    fetchSessionMock.mockRejectedValue(new ApiError(401, 'sign in first'))

    renderProtected()

    expect(await screen.findByText('login page')).toBeInTheDocument()
  })

  it('offers a retry when the server cannot be reached, rather than pretending it is a sign out', async () => {
    fetchSessionMock.mockRejectedValue(new TypeError('Failed to fetch'))

    renderProtected()

    expect(await screen.findByText('Could not reach the server.')).toBeInTheDocument()

    fetchSessionMock.mockResolvedValue({ username: 'admin' })
    await userEvent.click(screen.getByRole('button', { name: 'Retry' }))

    expect(await screen.findByText('hosts page')).toBeInTheDocument()
  })
})
