import { useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'

import { UNAUTHORIZED_EVENT } from '@/services/sessionEvents'

/**
 * Sends the visitor to the login page when the session ends.
 *
 * A twelve-hour session can expire while a dashboard is open on a wall display. Without this, every
 * request would fail with 401 and the live channel would reconnect forever, showing "connection
 * lost" instead of asking for a password.
 */
export function SessionExpiryGuard() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()

  useEffect(() => {
    function handleExpired() {
      queryClient.clear()
      navigate('/login', { replace: true })
    }

    window.addEventListener(UNAUTHORIZED_EVENT, handleExpired)
    return () => {
      window.removeEventListener(UNAUTHORIZED_EVENT, handleExpired)
    }
  }, [navigate, queryClient])

  return null
}
