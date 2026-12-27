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

  it('asks for a username and password, and does not show an OTP field yet', () => {
    renderLogin()

    expect(screen.getByLabelText('Username')).toBeRequired()
    expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'password')
    expect(screen.queryByLabelText('Two-factor code')).not.toBeInTheDocument()
  })

  it('does not allow an empty password to be sent', () => {
    renderLogin()

    expect(screen.getByRole('button', { name: 'Sign in' })).toBeDisabled()
  })

  it('signs in with username and password and moves on to the console', async () => {
    loginMock.mockResolvedValue({ username: 'admin' })
    renderLogin()

    await userEvent.type(screen.getByLabelText('Username'), 'admin')
    await userEvent.type(screen.getByLabelText('Password'), 'correct horse battery')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(loginMock).toHaveBeenCalledWith('admin', 'correct horse battery')
    expect(await screen.findByText('console')).toBeInTheDocument()
  })

  it('shows the reason the server gave and keeps the password typed', async () => {
    loginMock.mockRejectedValue(
      new ApiError(401, 'The username, password, or two-factor code is not correct.'),
    )
    renderLogin()

    await userEvent.type(screen.getByLabelText('Username'), 'admin')
    await userEvent.type(screen.getByLabelText('Password'), 'wrong password')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(
      await screen.findByText('The username, password, or two-factor code is not correct.'),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Password')).toHaveValue('wrong password')
  })

  it('shows a separate OTP step only when the server requires it', async () => {
    loginMock
      .mockResolvedValueOnce({ requires_two_factor: true })
      .mockResolvedValueOnce({ username: 'admin' })
    renderLogin()

    await userEvent.type(screen.getByLabelText('Username'), 'admin')
    await userEvent.type(screen.getByLabelText('Password'), 'correct horse battery')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByLabelText('Two-factor code')).toBeInTheDocument()
    expect(screen.queryByLabelText('Username')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Password')).not.toBeInTheDocument()
    expect(loginMock).toHaveBeenNthCalledWith(1, 'admin', 'correct horse battery')

    await userEvent.type(screen.getByLabelText('Two-factor code'), '123456')
    await userEvent.click(screen.getByRole('button', { name: 'Verify code' }))

    expect(loginMock).toHaveBeenNthCalledWith(2, 'admin', 'correct horse battery', '123456')
    expect(await screen.findByText('console')).toBeInTheDocument()
  })

  it('says so when the server cannot be reached', async () => {
    loginMock.mockRejectedValue(new TypeError('Failed to fetch'))
    renderLogin()

    await userEvent.type(screen.getByLabelText('Username'), 'admin')
    await userEvent.type(screen.getByLabelText('Password'), 'correct horse battery')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))

    expect(await screen.findByText('Could not reach the server. Try again.')).toBeInTheDocument()
  })
})
