import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

import { PublicTopBar } from '@/app/TopBar'
import { Button, Card, Input } from '@/components'
import { ApiError } from '@/services/api'
import { login } from '@/services/auth'

import { SESSION_QUERY_KEY, useSession } from './useSession'

interface LocationState {
  from?: string
}

export function LoginPage() {
  const [password, setPassword] = useState('')
  const [username, setUsername] = useState('')
  const [totpCode, setTotpCode] = useState('')
  const [step, setStep] = useState<'credentials' | 'two-factor'>('credentials')
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const navigate = useNavigate()
  const location = useLocation()
  const queryClient = useQueryClient()
  const session = useSession()

  const state = location.state as LocationState | null
  const destination = state?.from ?? '/console'
  const needsTwoFactor = step === 'two-factor'

  // Someone who is already signed in has no business on this page.
  useEffect(() => {
    if (session.isSuccess) {
      navigate(destination, { replace: true })
    }
  }, [session.isSuccess, destination, navigate])

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError(null)
    setIsSubmitting(true)

    try {
      const result = needsTwoFactor
        ? await login(username.trim(), password, totpCode)
        : await login(username.trim(), password)
      if ('requires_two_factor' in result) {
        setStep('two-factor')
        setTotpCode('')
        return
      }
      await finishLogin()
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : 'Could not reach the server. Try again.',
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  async function finishLogin() {
    await queryClient.invalidateQueries({ queryKey: SESSION_QUERY_KEY })
    navigate(destination, { replace: true })
  }

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <PublicTopBar />
      <main className="flex flex-1 items-center justify-center p-4">
        <Card className="w-full max-w-sm">
          <h1 className="text-page-title">PulseMonitor</h1>
          <p className="mt-1 text-label text-muted">
            {needsTwoFactor
              ? 'Enter the code from your authenticator app.'
              : 'Sign in to open the console.'}
          </p>

          <form className="mt-4 flex flex-col gap-3" onSubmit={handleSubmit} noValidate>
            {needsTwoFactor ? (
              <Input
                label="Two-factor code"
                type="text"
                inputMode="numeric"
                autoComplete="one-time-code"
                autoFocus
                maxLength={6}
                value={totpCode}
                disabled={isSubmitting}
                error={error ?? undefined}
                onChange={(event) => setTotpCode(event.target.value.replace(/\D/g, ''))}
              />
            ) : (
              <>
                <Input
                  label="Username"
                  type="text"
                  autoComplete="username"
                  autoFocus
                  required
                  value={username}
                  disabled={isSubmitting}
                  onChange={(event) => setUsername(event.target.value)}
                />
                <Input
                  label="Password"
                  type="password"
                  autoComplete="current-password"
                  value={password}
                  required
                  disabled={isSubmitting}
                  error={error ?? undefined}
                  onChange={(event) => setPassword(event.target.value)}
                />
              </>
            )}
            <Button
              type="submit"
              isLoading={isSubmitting}
              disabled={
                needsTwoFactor
                  ? totpCode.length !== 6
                  : username.trim().length === 0 || password.length === 0
              }
            >
              {needsTwoFactor ? 'Verify code' : 'Sign in'}
            </Button>
            {needsTwoFactor ? (
              <Button
                type="button"
                variant="secondary"
                disabled={isSubmitting}
                onClick={() => {
                  setError(null)
                  setTotpCode('')
                  setStep('credentials')
                }}
              >
                Back
              </Button>
            ) : null}
          </form>
        </Card>
      </main>
    </div>
  )
}
