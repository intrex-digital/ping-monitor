import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactNode } from 'react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { Phase11Page } from './Phase11Page'

const api = vi.hoisted(() => ({
  createUser: vi.fn(),
  deleteUser: vi.fn(),
  disableUserTotp: vi.fn(),
  fetchDirectoryConfig: vi.fn(),
  fetchUsers: vi.fn(),
  saveDirectoryConfig: vi.fn(),
  setupUserTotp: vi.fn(),
  updateUser: vi.fn(),
  verifyUserTotp: vi.fn(),
}))

vi.mock('@/app/AppLayout', () => ({
  AppLayout: ({ children }: { children: ReactNode }) => children,
}))

vi.mock('@/features/phase11/useInventorySites', () => ({
  useInventorySites: () => ({
    data: [{ id: 9, name: 'East site', parent_site_id: null, description: null }],
    error: null,
    isError: false,
    refetch: vi.fn(),
  }),
}))

vi.mock('@/services/phase11', () => api)

const managedUser = {
  id: 17,
  username: 'operator-one',
  role: 'viewer' as const,
  enabled: true,
  totp_enabled: false,
  directory_subject: null,
  failed_attempts: 0,
  locked_until: null,
  site_ids: [9],
  created_at: '2025-01-01T00:00:00Z',
}

function renderPage() {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  return render(
    <QueryClientProvider client={queryClient}>
      <Phase11Page />
    </QueryClientProvider>,
  )
}

describe('Phase11Page', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    api.fetchUsers.mockResolvedValue([managedUser])
    api.fetchDirectoryConfig.mockResolvedValue({
      enabled: false,
      kind: 'ldap',
      server: null,
      base_dn: null,
      bind_user: null,
      allowed_group: null,
      user_filter: '(sAMAccountName={username})',
    })
    api.updateUser.mockResolvedValue({ ...managedUser, role: 'operator' })
    api.setupUserTotp.mockResolvedValue({
      secret: 'JBSWY3DPEHPK3PXP',
      provisioning_uri: 'otpauth://totp/PulseMonitor:operator-one?secret=JBSWY3DPEHPK3PXP',
    })
    api.verifyUserTotp.mockResolvedValue({ enabled: true })
  })

  it('updates role, enabled state, password, and site scope', async () => {
    const user = userEvent.setup()
    renderPage()

    await waitFor(() => expect(api.fetchUsers).toHaveBeenCalled())
    await user.click(await screen.findByRole('button', { name: 'Edit' }))
    const editForm = screen.getByRole('heading', { name: 'Edit operator-one' }).closest('form')
    if (!editForm) throw new Error('edit form was not rendered')
    const edit = within(editForm)

    await user.selectOptions(edit.getByLabelText('Edited user role'), 'operator')
    await user.click(edit.getByLabelText('Account enabled'))
    await user.click(edit.getByRole('checkbox', { name: 'East site' }))
    await user.type(edit.getByLabelText('New password'), 'long-new-password')
    await user.click(edit.getByRole('button', { name: 'Save user' }))

    await waitFor(() =>
      expect(api.updateUser).toHaveBeenCalledWith(17, {
        role: 'operator',
        enabled: false,
        site_ids: [],
        password: 'long-new-password',
      }),
    )
  })

  it('only enables TOTP after a valid code is submitted', async () => {
    const user = userEvent.setup()
    renderPage()

    await user.click(await screen.findByRole('button', { name: 'Set up 2FA' }))
    expect(await screen.findByText('JBSWY3DPEHPK3PXP')).toBeInTheDocument()

    await user.type(screen.getByLabelText('TOTP verification code'), '123456')
    await user.click(screen.getByRole('button', { name: 'Verify 2FA' }))

    await waitFor(() => expect(api.verifyUserTotp).toHaveBeenCalledWith(17, '123456'))
  })
})
