import { useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'

import { Button } from '@/components'
import { logout } from '@/services/auth'

import { useSession } from '../auth/useSession'

/** A placeholder until the real dashboard arrives with TASK-025. */
export function DashboardPage() {
  const session = useSession()
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  async function handleSignOut() {
    await logout()
    queryClient.clear()
    navigate('/login', { replace: true })
  }

  return (
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col gap-4 p-6">
      <header className="flex items-center justify-between">
        <h1 className="text-page-title">PingMonitor</h1>
        <div className="flex items-center gap-3">
          <span className="text-label text-muted">{session.data?.username}</span>
          <Button variant="secondary" onClick={handleSignOut}>
            Sign out
          </Button>
        </div>
      </header>
      <p className="text-body text-muted">The monitoring dashboard arrives with TASK-025.</p>
    </main>
  )
}
