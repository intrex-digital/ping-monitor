import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router-dom'

import { Button } from '@/components'
import { ApiError } from '@/services/api'

import { useSession } from './useSession'

interface RequireSessionProps {
  children: ReactNode
}

/**
 * Sends a visitor without a session to the login page, and remembers where they were going.
 *
 * Being signed out and being unable to reach the server are different problems, so only the first
 * one redirects: the second offers a retry instead of pretending the visitor is a stranger.
 */
export function RequireSession({ children }: RequireSessionProps) {
  const session = useSession()
  const location = useLocation()

  if (session.isPending) {
    return <p className="p-8 text-body text-muted">Checking your session...</p>
  }

  if (session.isError) {
    const signedOut = session.error instanceof ApiError && session.error.status === 401

    if (signedOut) {
      return <Navigate to="/login" replace state={{ from: location.pathname }} />
    }

    return (
      <div className="flex flex-col items-start gap-3 p-8">
        <p className="text-body text-status-down">Could not reach the server.</p>
        <Button variant="secondary" onClick={() => void session.refetch()}>
          Retry
        </Button>
      </div>
    )
  }

  return <>{children}</>
}
