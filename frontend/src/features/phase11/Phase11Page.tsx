import {
  CheckCircle2,
  KeyRound,
  LockKeyhole,
  Plus,
  Search,
  ShieldCheck,
  UserRound,
  UsersRound,
  Trash2,
} from 'lucide-react'
import type { FormEvent } from 'react'
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { AppLayout } from '@/app/AppLayout'
import { Badge, Button, Card, Dialog, QueryErrors } from '@/components'
import { useInventorySites } from '@/features/phase11/useInventorySites'
import {
  createUser,
  deleteUser,
  disableUserTotp,
  fetchUsers,
  setupUserTotp,
  updateUser,
  verifyUserTotp,
  type ManagedUser,
  type TotpSetup,
  type UserUpdateInput,
} from '@/services/phase11'

const INPUT =
  'h-10 w-full rounded-control border border-control-border bg-surface px-3 text-body outline-none transition focus:border-primary focus:ring-2 focus:ring-primary/20'
const SELECT = `${INPUT} appearance-none`

function roleTone(role: ManagedUser['role']): 'up' | 'warning' | 'neutral' {
  if (role === 'admin') return 'warning'
  if (role === 'operator') return 'up'
  return 'neutral'
}

function initials(username: string) {
  return username
    .split(/[._-]/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join('')
    .slice(0, 2)
}

export function Phase11Page() {
  const queryClient = useQueryClient()
  const users = useQuery({ queryKey: ['managed-users'], queryFn: fetchUsers })
  const sites = useInventorySites()
  const [search, setSearch] = useState('')
  const [roleFilter, setRoleFilter] = useState<'all' | ManagedUser['role']>('all')
  const [statusFilter, setStatusFilter] = useState<'all' | 'enabled' | 'disabled'>('all')
  const [createOpen, setCreateOpen] = useState(false)
  const [editingUserId, setEditingUserId] = useState<number | null>(null)
  const [editRole, setEditRole] = useState<ManagedUser['role']>('viewer')
  const [editEnabled, setEditEnabled] = useState(true)
  const [editSiteIds, setEditSiteIds] = useState<number[]>([])
  const [editPassword, setEditPassword] = useState('')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<ManagedUser['role']>('viewer')
  const [siteIds, setSiteIds] = useState<number[]>([])
  const [totpUserId, setTotpUserId] = useState<number | null>(null)
  const [totpSetup, setTotpSetup] = useState<TotpSetup | null>(null)
  const [totpCode, setTotpCode] = useState('')
  const [error, setError] = useState<string | null>(null)

  const invalidateUsers = () => void queryClient.invalidateQueries({ queryKey: ['managed-users'] })

  const userMutation = useMutation({
    mutationFn: createUser,
    onSuccess: () => {
      setCreateOpen(false)
      setUsername('')
      setPassword('')
      setRole('viewer')
      setSiteIds([])
      setError(null)
      invalidateUsers()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const updateUserMutation = useMutation({
    mutationFn: ({ id, input }: { id: number; input: UserUpdateInput }) => updateUser(id, input),
    onSuccess: () => {
      setEditingUserId(null)
      setEditPassword('')
      setError(null)
      invalidateUsers()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const deleteUserMutation = useMutation({
    mutationFn: deleteUser,
    onSuccess: () => {
      setError(null)
      invalidateUsers()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const setupTotpMutation = useMutation({
    mutationFn: setupUserTotp,
    onSuccess: (setup, userId) => {
      setTotpUserId(userId)
      setTotpSetup(setup)
      setTotpCode('')
      setError(null)
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const verifyTotpMutation = useMutation({
    mutationFn: ({ userId, code }: { userId: number; code: string }) =>
      verifyUserTotp(userId, code),
    onSuccess: () => {
      setTotpSetup(null)
      setTotpUserId(null)
      setTotpCode('')
      setError(null)
      invalidateUsers()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const disableTotpMutation = useMutation({
    mutationFn: disableUserTotp,
    onSuccess: () => {
      setError(null)
      invalidateUsers()
    },
    onError: (cause: Error) => setError(cause.message),
  })

  const visibleUsers = useMemo(() => {
    const query = search.trim().toLowerCase()
    return (users.data ?? []).filter((user) => {
      const matchesSearch =
        !query ||
        user.username.toLowerCase().includes(query) ||
        user.role.toLowerCase().includes(query)
      const matchesRole = roleFilter === 'all' || user.role === roleFilter
      const matchesStatus =
        statusFilter === 'all' || (statusFilter === 'enabled' ? user.enabled : !user.enabled)
      return matchesSearch && matchesRole && matchesStatus
    })
  }, [roleFilter, search, statusFilter, users.data])

  const editingUser =
    editingUserId === null
      ? null
      : ((users.data ?? []).find((user) => user.id === editingUserId) ?? null)
  const totpUser =
    totpUserId === null ? null : ((users.data ?? []).find((user) => user.id === totpUserId) ?? null)
  const totalUsers = users.data?.length ?? 0
  const enabledUsers = (users.data ?? []).filter((user) => user.enabled).length
  const twoFactorUsers = (users.data ?? []).filter((user) => user.totp_enabled).length
  const lockedUsers = (users.data ?? []).filter((user) => user.locked_until).length

  function beginEdit(user: ManagedUser) {
    setEditingUserId(user.id)
    setEditRole(user.role)
    setEditEnabled(user.enabled)
    setEditSiteIds(user.site_ids)
    setEditPassword('')
    setError(null)
  }

  function saveUserChanges(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (editingUserId === null) return
    const input: UserUpdateInput = {
      role: editRole,
      enabled: editEnabled,
      site_ids: editSiteIds,
    }
    if (editPassword) input.password = editPassword
    updateUserMutation.mutate({ id: editingUserId, input })
  }

  function verifyTotp(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (totpUserId !== null) {
      verifyTotpMutation.mutate({ userId: totpUserId, code: totpCode })
    }
  }

  function toggleSite(
    id: number,
    checked: boolean,
    current: number[],
    set: (ids: number[]) => void,
  ) {
    set(checked ? [...current, id] : current.filter((siteId) => siteId !== id))
  }

  return (
    <AppLayout>
      <div className="flex flex-col gap-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="mb-1 text-label font-medium text-primary">System / Users</p>
            <h1 className="text-page-title">User management</h1>
            <p className="mt-1 max-w-2xl text-body text-muted">
              Create accounts, assign least-privilege roles, scope access to sites, and protect
              sign-in with two-factor authentication.
            </p>
          </div>
          <Button onClick={() => setCreateOpen(true)} size="touch">
            <Plus aria-hidden="true" className="size-4" />
            Add user
          </Button>
        </div>

        <QueryErrors
          items={[
            {
              resource: 'users',
              isError: users.isError,
              error: users.error,
              onRetry: () => void users.refetch(),
            },
            {
              resource: 'sites',
              isError: sites.isError,
              error: sites.error,
              onRetry: () => void sites.refetch(),
            },
          ]}
        />
        {error ? (
          <p
            role="alert"
            className="rounded-control border border-status-down-bg bg-status-down-bg px-3 py-2 text-body text-status-down"
          >
            {error}
          </p>
        ) : null}

        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Card className="relative overflow-hidden">
            <div className="absolute right-3 top-3 rounded-control bg-primary/10 p-2 text-primary">
              <UsersRound aria-hidden="true" className="size-5" />
            </div>
            <p className="text-label text-muted">Total users</p>
            <p className="mt-2 text-summary">{totalUsers}</p>
            <p className="mt-1 text-label text-muted">Managed accounts</p>
          </Card>
          <Card className="relative overflow-hidden">
            <div className="absolute right-3 top-3 rounded-control bg-status-up-bg p-2 text-status-up">
              <CheckCircle2 aria-hidden="true" className="size-5" />
            </div>
            <p className="text-label text-muted">Enabled</p>
            <p className="mt-2 text-summary">{enabledUsers}</p>
            <p className="mt-1 text-label text-muted">{totalUsers - enabledUsers} disabled</p>
          </Card>
          <Card className="relative overflow-hidden">
            <div className="absolute right-3 top-3 rounded-control bg-status-warning-bg p-2 text-status-warning">
              <ShieldCheck aria-hidden="true" className="size-5" />
            </div>
            <p className="text-label text-muted">Two-factor enabled</p>
            <p className="mt-2 text-summary">{twoFactorUsers}</p>
            <p className="mt-1 text-label text-muted">{totalUsers - twoFactorUsers} without 2FA</p>
          </Card>
          <Card className="relative overflow-hidden">
            <div className="absolute right-3 top-3 rounded-control bg-status-down-bg p-2 text-status-down">
              <LockKeyhole aria-hidden="true" className="size-5" />
            </div>
            <p className="text-label text-muted">Locked accounts</p>
            <p className="mt-2 text-summary">{lockedUsers}</p>
            <p className="mt-1 text-label text-muted">Temporary sign-in lock</p>
          </Card>
        </div>

        <Card className="p-0">
          <div className="flex flex-wrap items-center gap-2 border-b border-border p-3">
            <label className="flex h-10 min-w-64 flex-1 items-center gap-2 rounded-control border border-control-border bg-surface px-3">
              <Search aria-hidden="true" className="size-4 text-muted" />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search username or role"
                className="min-w-0 flex-1 bg-transparent text-body outline-none"
                aria-label="Search users"
              />
            </label>
            <select
              value={roleFilter}
              onChange={(event) => setRoleFilter(event.target.value as typeof roleFilter)}
              className="h-10 rounded-control border border-control-border bg-surface px-3 text-label"
              aria-label="Filter by role"
            >
              <option value="all">All roles</option>
              <option value="admin">Admin</option>
              <option value="operator">Operator</option>
              <option value="viewer">Viewer</option>
            </select>
            <select
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value as typeof statusFilter)}
              className="h-10 rounded-control border border-control-border bg-surface px-3 text-label"
              aria-label="Filter by account status"
            >
              <option value="all">All statuses</option>
              <option value="enabled">Enabled</option>
              <option value="disabled">Disabled</option>
            </select>
            <span className="ml-auto text-label text-muted">
              {visibleUsers.length} of {totalUsers}
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-body">
              <thead className="border-b border-border bg-background text-label text-muted">
                <tr>
                  <th className="px-4 py-3 font-medium">User</th>
                  <th className="px-4 py-3 font-medium">Role</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium">Site scope</th>
                  <th className="px-4 py-3 font-medium">Security</th>
                  <th className="px-4 py-3 text-right font-medium">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {visibleUsers.map((user) => (
                  <tr key={user.id} className="transition hover:bg-background/60">
                    <td className="px-4 py-3">
                      <div className="flex items-center gap-3">
                        <div className="flex size-9 shrink-0 items-center justify-center rounded-full bg-primary/10 text-label font-semibold text-primary">
                          {initials(user.username)}
                        </div>
                        <div>
                          <p className="font-medium text-ink">{user.username}</p>
                          <p className="text-label text-muted">ID {user.id}</p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <Badge tone={roleTone(user.role)}>{user.role}</Badge>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1">
                        <Badge tone={user.enabled ? 'up' : 'down'}>
                          {user.enabled ? 'Enabled' : 'Disabled'}
                        </Badge>
                        {user.locked_until ? <Badge tone="warning">Locked</Badge> : null}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span className="text-label text-muted">
                        {user.site_ids.length === 0
                          ? 'Unrestricted'
                          : `${user.site_ids.length} site${user.site_ids.length === 1 ? '' : 's'}`}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      <Badge tone={user.totp_enabled ? 'up' : 'neutral'}>
                        {user.totp_enabled ? '2FA enabled' : '2FA off'}
                      </Badge>
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex justify-end gap-1">
                        <Button variant="secondary" onClick={() => beginEdit(user)}>
                          Edit
                        </Button>
                        {user.totp_enabled ? (
                          <Button
                            variant="secondary"
                            disabled={disableTotpMutation.isPending}
                            onClick={() => {
                              if (
                                window.confirm(
                                  `Disable two-factor authentication for ${user.username}?`,
                                )
                              ) {
                                disableTotpMutation.mutate(user.id)
                              }
                            }}
                          >
                            Disable 2FA
                          </Button>
                        ) : (
                          <Button
                            variant="secondary"
                            disabled={setupTotpMutation.isPending}
                            onClick={() => setupTotpMutation.mutate(user.id)}
                          >
                            Set up 2FA
                          </Button>
                        )}
                        <button
                          type="button"
                          aria-label={`Delete ${user.username}`}
                          title={`Delete ${user.username}`}
                          className="inline-flex size-9 items-center justify-center rounded-control text-muted hover:bg-status-down-bg hover:text-status-down"
                          onClick={() => {
                            if (window.confirm(`Delete user ${user.username}?`)) {
                              deleteUserMutation.mutate(user.id)
                            }
                          }}
                        >
                          <Trash2 aria-hidden="true" className="size-4" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {visibleUsers.length === 0 ? (
              <div className="p-10 text-center">
                <UserRound aria-hidden="true" className="mx-auto size-8 text-muted" />
                <p className="mt-2 font-medium text-ink">No users match these filters</p>
                <p className="mt-1 text-label text-muted">
                  Clear a filter or search for another username.
                </p>
              </div>
            ) : null}
          </div>
        </Card>
      </div>

      <Dialog open={createOpen} title="Add user" onClose={() => setCreateOpen(false)} size="lg">
        <form
          onSubmit={(event) => {
            event.preventDefault()
            userMutation.mutate({
              username,
              password,
              role,
              enabled: true,
              site_ids: siteIds,
            })
          }}
          className="grid gap-4 sm:grid-cols-2"
        >
          <label className="text-label font-medium">
            Username
            <input
              className={`${INPUT} mt-1`}
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoComplete="username"
            />
          </label>
          <label className="text-label font-medium">
            Temporary password
            <input
              className={`${INPUT} mt-1`}
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              type="password"
              autoComplete="new-password"
            />
            <span className="mt-1 block text-label text-muted">Minimum 12 characters.</span>
          </label>
          <label className="text-label font-medium">
            Role
            <select
              className={`${SELECT} mt-1`}
              value={role}
              onChange={(event) => setRole(event.target.value as ManagedUser['role'])}
            >
              <option value="admin">Admin</option>
              <option value="operator">Operator</option>
              <option value="viewer">Viewer</option>
            </select>
          </label>
          <div className="rounded-control border border-border bg-background p-3 text-label text-muted">
            <p className="font-medium text-ink">Role guidance</p>
            <p className="mt-1">
              Admin manages users and system policy. Operator runs monitoring workflows. Viewer has
              read-only access.
            </p>
          </div>
          <fieldset className="sm:col-span-2">
            <legend className="text-label font-medium">Site scope</legend>
            <p className="mt-1 text-label text-muted">
              Empty means unrestricted. Assigned sites include descendants.
            </p>
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              {(sites.data ?? []).map((site) => (
                <label
                  key={site.id}
                  className="flex items-center gap-2 rounded-control border border-border p-2 text-label"
                >
                  <input
                    type="checkbox"
                    checked={siteIds.includes(site.id)}
                    onChange={(event) =>
                      toggleSite(site.id, event.target.checked, siteIds, setSiteIds)
                    }
                  />
                  {site.name}
                </label>
              ))}
            </div>
          </fieldset>
          <div className="flex justify-end gap-2 sm:col-span-2">
            <Button variant="secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button
              type="submit"
              disabled={!username || password.length < 12}
              isLoading={userMutation.isPending}
            >
              Create user
            </Button>
          </div>
        </form>
      </Dialog>

      <Dialog
        open={editingUser !== null}
        title={editingUser ? `Edit ${editingUser.username}` : 'Edit user'}
        onClose={() => setEditingUserId(null)}
        size="lg"
      >
        {editingUser ? (
          <form onSubmit={saveUserChanges} className="grid gap-4 sm:grid-cols-2">
            <label className="text-label font-medium">
              Role
              <select
                className={`${SELECT} mt-1`}
                value={editRole}
                onChange={(event) => setEditRole(event.target.value as ManagedUser['role'])}
                aria-label="Edited user role"
              >
                <option value="admin">Admin</option>
                <option value="operator">Operator</option>
                <option value="viewer">Viewer</option>
              </select>
            </label>
            <label className="flex h-10 items-center gap-2 self-end rounded-control border border-border px-3 text-label">
              <input
                type="checkbox"
                checked={editEnabled}
                onChange={(event) => setEditEnabled(event.target.checked)}
              />
              Account enabled
            </label>
            <label className="text-label font-medium sm:col-span-2">
              New password
              <input
                className={`${INPUT} mt-1`}
                value={editPassword}
                onChange={(event) => setEditPassword(event.target.value)}
                type="password"
                autoComplete="new-password"
                aria-label="New password"
              />
              <span className="mt-1 block text-label text-muted">
                Leave blank to keep the current password.
              </span>
            </label>
            <fieldset className="sm:col-span-2">
              <legend className="text-label font-medium">Site scope</legend>
              <p className="mt-1 text-label text-muted">Empty means unrestricted.</p>
              <div className="mt-2 grid gap-2 sm:grid-cols-2">
                {(sites.data ?? []).map((site) => (
                  <label
                    key={site.id}
                    className="flex items-center gap-2 rounded-control border border-border p-2 text-label"
                  >
                    <input
                      type="checkbox"
                      checked={editSiteIds.includes(site.id)}
                      onChange={(event) =>
                        toggleSite(site.id, event.target.checked, editSiteIds, setEditSiteIds)
                      }
                    />
                    {site.name}
                  </label>
                ))}
              </div>
            </fieldset>
            <div className="flex justify-end gap-2 sm:col-span-2">
              <Button variant="secondary" onClick={() => setEditingUserId(null)}>
                Cancel
              </Button>
              <Button
                type="submit"
                isLoading={updateUserMutation.isPending}
                disabled={editPassword.length > 0 && editPassword.length < 12}
              >
                Save changes
              </Button>
            </div>
          </form>
        ) : null}
      </Dialog>

      <Dialog
        open={totpSetup !== null}
        title={
          totpUser ? `Set up 2FA for ${totpUser.username}` : 'Set up two-factor authentication'
        }
        onClose={() => {
          setTotpSetup(null)
          setTotpUserId(null)
          setTotpCode('')
        }}
      >
        {totpSetup ? (
          <form onSubmit={verifyTotp} className="grid gap-4">
            <div className="rounded-control border border-primary/20 bg-primary/5 p-3 text-label">
              <p className="font-medium text-ink">1. Add this account to your authenticator app</p>
              <p className="mt-1 text-muted">Scan the setup link or enter the secret below.</p>
            </div>
            <a
              className="inline-flex items-center gap-2 text-label font-medium text-primary underline"
              href={totpSetup.provisioning_uri}
            >
              <KeyRound aria-hidden="true" className="size-4" />
              Open authenticator setup
            </a>
            <code className="break-all rounded-control bg-background p-3 font-mono text-label">
              {totpSetup.secret}
            </code>
            <label className="text-label font-medium">
              2. Enter the current six-digit code
              <input
                className={`${INPUT} mt-1 font-mono`}
                value={totpCode}
                onChange={(event) => setTotpCode(event.target.value)}
                inputMode="numeric"
                autoComplete="one-time-code"
                aria-label="TOTP verification code"
              />
            </label>
            <div className="flex justify-end gap-2">
              <Button
                variant="secondary"
                onClick={() => {
                  setTotpSetup(null)
                  setTotpUserId(null)
                  setTotpCode('')
                }}
              >
                Cancel
              </Button>
              <Button
                type="submit"
                isLoading={verifyTotpMutation.isPending}
                disabled={totpCode.length < 6}
              >
                Verify 2FA
              </Button>
            </div>
          </form>
        ) : null}
      </Dialog>
    </AppLayout>
  )
}
