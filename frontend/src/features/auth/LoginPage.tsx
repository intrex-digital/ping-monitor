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
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)

  const navigate = useNavigate()
  const location = useLocation()
  const queryClient = useQueryClient()
  const session = useSession()

  const state = location.state as LocationState | null
  const destination = state?.from ?? '/console'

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
      if (username || totpCode) {
        await login(password, username || undefined, totpCode || undefined)
      } else {
        await login(password)
      }
      await queryClient.invalidateQueries({ queryKey: SESSION_QUERY_KEY })
      navigate(destination, { replace: true })
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : 'Could not reach the server. Try again.',
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <PublicTopBar />
      <main className="flex flex-1 items-center justify-center p-4">
        <Card className="w-full max-w-sm">
          <h1 className="text-page-title">PulseMonitor</h1>
          <p className="mt-1 text-label text-muted">Sign in to open the console.</p>

          <form className="mt-4 flex flex-col gap-3" onSubmit={handleSubmit} noValidate>
            <Input
              label="Username (optional)"
              type="text"
              autoComplete="username"
              value={username}
              disabled={isSubmitting}
              onChange={(event) => setUsername(event.target.value)}
            />
            <Input
              label="Password"
              type="password"
              autoComplete="current-password"
              autoFocus
              value={password}
              disabled={isSubmitting}
              error={error ?? undefined}
              onChange={(event) => setPassword(event.target.value)}
            />
            <Input
              label="Two-factor code (if enabled)"
              type="text"
              inputMode="numeric"
              autoComplete="one-time-code"
              value={totpCode}
              disabled={isSubmitting}
              onChange={(event) => setTotpCode(event.target.value)}
            />
            <Button type="submit" isLoading={isSubmitting} disabled={password.length === 0}>
              Sign in
            </Button>
          </form>
        </Card>
      </main>
    </div>
  )
}
