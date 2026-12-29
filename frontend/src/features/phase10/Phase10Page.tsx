import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { AppLayout } from '@/app/AppLayout'
import { Button, Card, QueryErrors } from '@/components'
import {
  createApiToken,
  fetchApiTokens,
  revokeApiToken,
  rotateApiToken,
  type ApiScope,
} from '@/services/phase10'

const INPUT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body'

export function Phase10Page() {
  const queryClient = useQueryClient()
  const tokens = useQuery({
    queryKey: ['api-tokens'],
    queryFn: fetchApiTokens,
  })
  const [name, setName] = useState('')
  const [scopes, setScopes] = useState<ApiScope[]>(['read'])
  const [expiresAt, setExpiresAt] = useState('')
  const [createdToken, setCreatedToken] = useState('')
  const [error, setError] = useState<string | null>(null)

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ['api-tokens'] })
  }
  const createMutation = useMutation({
    mutationFn: createApiToken,
    onSuccess: (token) => {
      setCreatedToken(token.token ?? '')
      setName('')
      setError(null)
      invalidate()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const revokeMutation = useMutation({
    mutationFn: revokeApiToken,
    onSuccess: invalidate,
    onError: (cause: Error) => setError(cause.message),
  })
  const rotateMutation = useMutation({
    mutationFn: rotateApiToken,
    onSuccess: (token) => {
      setCreatedToken(token.token ?? '')
      invalidate()
    },
    onError: (cause: Error) => setError(cause.message),
  })

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-section-title">API, exports and IPv6</h1>
          <p className="text-label text-muted">
            Scoped automation tokens, Prometheus metrics and IPv6-ready target APIs.
          </p>
        </div>
        <QueryErrors
          items={[
            {
              resource: 'API tokens',
              isError: tokens.isError,
              error: tokens.error,
              onRetry: () => void tokens.refetch(),
            },
          ]}
        />
        {error ? (
          <p role="alert" className="text-body text-status-down">
            {error}
          </p>
        ) : null}

        <Card>
          <h2 className="mb-2 text-subsection-title">API tokens</h2>
          <div className="grid gap-2 sm:grid-cols-2">
            <input
              className={INPUT}
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder="Automation token name"
              aria-label="Automation token name"
            />
            <input
              className={INPUT}
              type="datetime-local"
              value={expiresAt}
              onChange={(event) => setExpiresAt(event.target.value)}
              aria-label="Token expiry"
            />
            <fieldset className="flex flex-wrap gap-3 text-label sm:col-span-2">
              <legend className="mb-1 font-medium">Scopes</legend>
              {(
                ['read', 'targets:write', 'alerts:write', 'metrics:read', 'export'] as ApiScope[]
              ).map((scope) => (
                <label key={scope} className="flex items-center gap-1">
                  <input
                    type="checkbox"
                    checked={scopes.includes(scope)}
                    onChange={(event) =>
                      setScopes((current) =>
                        event.target.checked
                          ? [...current, scope]
                          : current.filter((value) => value !== scope),
                      )
                    }
                  />
                  {scope}
                </label>
              ))}
            </fieldset>
            <Button
              onClick={() =>
                createMutation.mutate({
                  name,
                  scopes,
                  expires_at: expiresAt ? new Date(expiresAt).toISOString() : null,
                })
              }
              disabled={!name || scopes.length === 0}
            >
              Create token
            </Button>
          </div>
          {createdToken ? (
            <p className="mt-3 break-all rounded-control border border-border p-2 font-mono text-label">
              Secret token (shown once): {createdToken}
            </p>
          ) : null}
          <ul className="mt-3 divide-y divide-border">
            {(tokens.data ?? []).map((token) => (
              <li
                key={token.id}
                className="flex flex-wrap items-center justify-between gap-2 py-2 text-body"
              >
                <span>
                  {token.name} · {token.prefix}… · {token.scopes.join(', ')} ·{' '}
                  {token.enabled ? 'enabled' : 'revoked'}
                  {token.expires_at
                    ? ` · expires ${new Date(token.expires_at).toLocaleString()}`
                    : ''}
                </span>
                <span className="flex gap-2">
                  {token.enabled ? (
                    <>
                      <Button variant="secondary" onClick={() => rotateMutation.mutate(token.id)}>
                        Rotate
                      </Button>
                      <Button variant="secondary" onClick={() => revokeMutation.mutate(token.id)}>
                        Revoke
                      </Button>
                    </>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        </Card>

        <Card>
          <h2 className="mb-2 text-subsection-title">Metrics and exports</h2>
          <ul className="list-disc pl-5 text-body">
            <li>
              Prometheus: <code>/api/metrics</code>, enabled with{' '}
              <code>PINGMONITOR_METRICS_ENABLED=1</code>, Bearer <code>metrics:read</code>.
            </li>
            <li>
              CSV export: <code>/api/exports?scope=targets|incidents|telemetry|topology</code>,
              Bearer <code>export</code>.
            </li>
            <li>
              IPv6 literals and hostnames use standard address parsing. ICMPv6 echo and IPv6 PMTUD
              are explicitly unsupported until a native implementation is available.
            </li>
          </ul>
        </Card>
      </div>
    </AppLayout>
  )
}
