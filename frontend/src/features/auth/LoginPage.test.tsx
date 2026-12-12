import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/services/api'

import { LoginPage } from './LoginPage'

const loginMock = vi.hoisted(() => vi.fn())
const fetchSessionMock = vi.hoisted(() => vi.fn())

vi.mock('@/services/auth', () => ({
  login: loginMock,
  logout: vi.fn(),
  fetchSession: fetchSessionMock,
}))

function renderLogin() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })

  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/login']}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/console" element={<p>console</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('LoginPage', () => {
  beforeEach(() => {
    loginMock.mockReset()
    // Nobody is signed in yet, which is why the visitor is on this page.
    fetchSessionMock.mockRejectedValue(new ApiError(401, 'sign in first'))
  })

  it('asks for the password and nothing else', () => {
    renderLogin()

    expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'password')
    expect(screen.queryByLabelText('Username')).not.toBeInTheDocument()
  })

  it('does not allow an empty password to be sent', () => {
    renderLogin()

    expect(screen.getByRole('button', { name: 'Sign in' })).toBeDisabled()
  })

  it('signs in and moves on to the console', async () => {
    loginMock.mockResolvedValue({ username: 'admin' })
    renderLogin()

    await userEvent.type(screen.getByLabelText('Password'), 'correct horse battery')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(loginMock).toHaveBeenCalledWith('correct horse battery')
    expect(await screen.findByText('console')).toBeInTheDocument()
  })

  it('shows the reason the server gave and keeps the password typed', async () => {
    loginMock.mockRejectedValue(new ApiError(401, 'The password is not correct.'))
    renderLogin()

    await userEvent.type(screen.getByLabelText('Password'), 'wrong password')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByText('The password is not correct.')).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toHaveValue('wrong password')
  })

  it('says so when the server cannot be reached', async () => {
    loginMock.mockRejectedValue(new TypeError('Failed to fetch'))
    renderLogin()

    await userEvent.type(screen.getByLabelText('Password'), 'correct horse battery')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByText('Could not reach the server. Try again.')).toBeInTheDocument()
  })
})
