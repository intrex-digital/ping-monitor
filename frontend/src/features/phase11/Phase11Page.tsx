import type { FormEvent } from 'react'
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { AppLayout } from '@/app/AppLayout'
import { Button, Card, QueryErrors } from '@/components'
import { useInventorySites } from '@/features/phase11/useInventorySites'
import {
  createUser,
  deleteUser,
  disableUserTotp,
  fetchDirectoryConfig,
  fetchUsers,
  saveDirectoryConfig,
  setupUserTotp,
  updateUser,
  verifyUserTotp,
  type ManagedUser,
  type TotpSetup,
  type UserUpdateInput,
} from '@/services/phase11'

const INPUT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body'

export function Phase11Page() {
  const queryClient = useQueryClient()
  const users = useQuery({ queryKey: ['managed-users'], queryFn: fetchUsers })
  const directory = useQuery({
    queryKey: ['directory-config'],
    queryFn: fetchDirectoryConfig,
  })
  const sites = useInventorySites()
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<'admin' | 'operator' | 'viewer'>('viewer')
  const [siteIds, setSiteIds] = useState<number[]>([])
  const [editingUserId, setEditingUserId] = useState<number | null>(null)
  const [editRole, setEditRole] = useState<ManagedUser['role']>('viewer')
  const [editEnabled, setEditEnabled] = useState(true)
  const [editSiteIds, setEditSiteIds] = useState<number[]>([])
  const [editPassword, setEditPassword] = useState('')
  const [totpUserId, setTotpUserId] = useState<number | null>(null)
  const [totpSetup, setTotpSetup] = useState<TotpSetup | null>(null)
  const [totpCode, setTotpCode] = useState('')
  const [directoryEnabled, setDirectoryEnabled] = useState(false)
  const [server, setServer] = useState('')
  const [baseDn, setBaseDn] = useState('')
  const [bindUser, setBindUser] = useState('')
  const [bindPassword, setBindPassword] = useState('')
  const [error, setError] = useState<string | null>(null)

  const userMutation = useMutation({
    mutationFn: createUser,
    onSuccess: () => {
      setUsername('')
      setPassword('')
      setError(null)
      void queryClient.invalidateQueries({ queryKey: ['managed-users'] })
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const updateUserMutation = useMutation({
    mutationFn: ({ id, input }: { id: number; input: UserUpdateInput }) => updateUser(id, input),
    onSuccess: () => {
      setEditingUserId(null)
      setEditPassword('')
      setError(null)
      void queryClient.invalidateQueries({ queryKey: ['managed-users'] })
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const deleteUserMutation = useMutation({
    mutationFn: deleteUser,
    onSuccess: () => {
      setError(null)
      setEditingUserId(null)
      void queryClient.invalidateQueries({ queryKey: ['managed-users'] })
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
      void queryClient.invalidateQueries({ queryKey: ['managed-users'] })
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const disableTotpMutation = useMutation({
    mutationFn: disableUserTotp,
    onSuccess: () => {
      setError(null)
      void queryClient.invalidateQueries({ queryKey: ['managed-users'] })
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const directoryMutation = useMutation({
    mutationFn: saveDirectoryConfig,
    onSuccess: () => {
      setBindPassword('')
      setError(null)
      void queryClient.invalidateQueries({ queryKey: ['directory-config'] })
    },
    onError: (cause: Error) => setError(cause.message),
  })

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

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-section-title">Users and enterprise auth</h1>
          <p className="text-label text-muted">
            Roles, site scopes, TOTP and optional LDAP/AD authentication.
          </p>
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
              resource: 'directory configuration',
              isError: directory.isError,
              error: directory.error,
              onRetry: () => void directory.refetch(),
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
          <p role="alert" className="text-body text-status-down">
            {error}
          </p>
        ) : null}

        <div className="grid gap-3 lg:grid-cols-2">
          <Card>
            <h2 className="mb-2 text-subsection-title">Users</h2>
            <div className="grid gap-2 sm:grid-cols-2">
              <input
                className={INPUT}
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                placeholder="Username"
                aria-label="Username"
              />
              <input
                className={INPUT}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                type="password"
                placeholder="Password"
                aria-label="Password"
              />
              <select
                className={INPUT}
                value={role}
                onChange={(event) => setRole(event.target.value as 'admin' | 'operator' | 'viewer')}
              >
                <option value="admin">Admin</option>
                <option value="operator">Operator</option>
                <option value="viewer">Viewer</option>
              </select>
              <fieldset className="sm:col-span-2">
                <legend className="mb-1 text-label font-medium">Site scope</legend>
                <p className="mb-2 text-label text-muted">
                  Empty means unrestricted. Assigned sites include descendants; unassigned resources
                  remain visible.
                </p>
                {(sites.data ?? []).map((site) => (
                  <label key={site.id} className="mr-3 inline-flex items-center gap-1 text-label">
                    <input
                      type="checkbox"
                      checked={siteIds.includes(site.id)}
                      onChange={(event) =>
                        setSiteIds((current) =>
                          event.target.checked
                            ? [...current, site.id]
                            : current.filter((id) => id !== site.id),
                        )
                      }
                    />
                    {site.name}
                  </label>
                ))}
              </fieldset>
              <Button
                onClick={() =>
                  userMutation.mutate({
                    username,
                    password,
                    role,
                    enabled: true,
                    site_ids: siteIds,
                  })
                }
                disabled={!username || password.length < 12}
                isLoading={userMutation.isPending}
              >
                Create user
              </Button>
            </div>
            <ul className="mt-3 divide-y divide-border">
              {(users.data ?? []).map((user) => (
                <li
                  key={user.id}
                  className="flex flex-wrap items-center justify-between gap-2 py-2 text-body"
                >
                  <span>
                    {user.username} · {user.role} · {user.enabled ? 'enabled' : 'disabled'} ·{' '}
                    {user.totp_enabled ? '2FA enabled' : '2FA off'} · {user.site_ids.length} site(s)
                    {user.locked_until ? ' · locked' : ''}
                  </span>
                  <span className="flex flex-wrap gap-2">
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
                    <Button
                      variant="destructive"
                      disabled={deleteUserMutation.isPending}
                      onClick={() => {
                        if (window.confirm(`Delete user ${user.username}?`)) {
                          deleteUserMutation.mutate(user.id)
                        }
                      }}
                    >
                      Delete
                    </Button>
                  </span>
                </li>
              ))}
            </ul>
            {editingUserId !== null ? (
              <form
                className="mt-4 grid gap-2 border-t border-border pt-4"
                onSubmit={saveUserChanges}
              >
                <h3 className="text-subsection-title">
                  Edit {users.data?.find((user) => user.id === editingUserId)?.username ?? 'user'}
                </h3>
                <select
                  className={INPUT}
                  value={editRole}
                  onChange={(event) => setEditRole(event.target.value as ManagedUser['role'])}
                  aria-label="Edited user role"
                >
                  <option value="admin">Admin</option>
                  <option value="operator">Operator</option>
                  <option value="viewer">Viewer</option>
                </select>
                <label className="flex items-center gap-2 text-label">
                  <input
                    type="checkbox"
                    checked={editEnabled}
                    onChange={(event) => setEditEnabled(event.target.checked)}
                  />
                  Account enabled
                </label>
                <input
                  className={INPUT}
                  value={editPassword}
                  onChange={(event) => setEditPassword(event.target.value)}
                  type="password"
                  placeholder="New password (optional)"
                  aria-label="New password"
                  minLength={12}
                />
                <fieldset>
                  <legend className="mb-1 text-label font-medium">Site scope</legend>
                  <p className="mb-2 text-label text-muted">
                    Empty means unrestricted. Assigned sites include descendants.
                  </p>
                  {(sites.data ?? []).map((site) => (
                    <label key={site.id} className="mr-3 inline-flex items-center gap-1 text-label">
                      <input
                        type="checkbox"
                        checked={editSiteIds.includes(site.id)}
                        onChange={(event) =>
                          setEditSiteIds((current) =>
                            event.target.checked
                              ? [...current, site.id]
                              : current.filter((id) => id !== site.id),
                          )
                        }
                      />
                      {site.name}
                    </label>
                  ))}
                </fieldset>
                <div className="flex gap-2">
                  <Button
                    type="submit"
                    isLoading={updateUserMutation.isPending}
                    disabled={editPassword.length > 0 && editPassword.length < 12}
                  >
                    Save user
                  </Button>
                  <Button
                    variant="secondary"
                    onClick={() => {
                      setEditingUserId(null)
                      setEditPassword('')
                    }}
                  >
                    Cancel
                  </Button>
                </div>
              </form>
            ) : null}
            {totpSetup && totpUserId !== null ? (
              <form className="mt-4 grid gap-2 border-t border-border pt-4" onSubmit={verifyTotp}>
                <h3 className="text-subsection-title">Configure authenticator app</h3>
                <p className="text-label text-muted">
                  Scan the provisioning URI or enter this secret, then verify a current code.
                </p>
                <a
                  className="break-all text-label text-primary underline"
                  href={totpSetup.provisioning_uri}
                >
                  Open authenticator setup
                </a>
                <code className="break-all rounded-control bg-background p-2 text-label">
                  {totpSetup.secret}
                </code>
                <input
                  className={INPUT}
                  value={totpCode}
                  onChange={(event) => setTotpCode(event.target.value)}
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  aria-label="TOTP verification code"
                />
                <div className="flex gap-2">
                  <Button
                    type="submit"
                    isLoading={verifyTotpMutation.isPending}
                    disabled={totpCode.length < 6}
                  >
                    Verify 2FA
                  </Button>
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
                </div>
              </form>
            ) : null}
          </Card>

          <Card>
            <h2 className="mb-2 text-subsection-title">LDAP / Active Directory</h2>
            <div className="grid gap-2 sm:grid-cols-2">
              <label className="flex items-center gap-2 text-label sm:col-span-2">
                <input
                  type="checkbox"
                  checked={directoryEnabled}
                  onChange={(event) => setDirectoryEnabled(event.target.checked)}
                />
                Enable directory authentication
              </label>
              <input
                className={INPUT}
                value={server}
                onChange={(event) => setServer(event.target.value)}
                placeholder="LDAP server"
                aria-label="LDAP server"
              />
              <input
                className={INPUT}
                value={baseDn}
                onChange={(event) => setBaseDn(event.target.value)}
                placeholder="Base DN"
                aria-label="Base DN"
              />
              <input
                className={INPUT}
                value={bindUser}
                onChange={(event) => setBindUser(event.target.value)}
                placeholder="Bind user"
                aria-label="Bind user"
              />
              <input
                className={INPUT}
                value={bindPassword}
                onChange={(event) => setBindPassword(event.target.value)}
                type="password"
                placeholder="Bind password"
                aria-label="Bind password"
              />
              <Button
                onClick={() =>
                  directoryMutation.mutate({
                    enabled: directoryEnabled,
                    kind: 'ldap',
                    server: server || null,
                    base_dn: baseDn || null,
                    bind_user: bindUser || null,
                    bind_password: bindPassword || undefined,
                    allowed_group: null,
                    user_filter: '(sAMAccountName={username})',
                  })
                }
                disabled={directoryEnabled && (!server || !baseDn)}
              >
                Save directory
              </Button>
            </div>
            {directory.data ? (
              <p className="mt-3 text-label text-muted">
                Saved directory: {directory.data.enabled ? 'enabled' : 'disabled'} ·{' '}
                {directory.data.server ?? 'no server'}
              </p>
            ) : null}
          </Card>
        </div>
      </div>
    </AppLayout>
  )
}
