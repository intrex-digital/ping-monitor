import { Activity, Eye, LogOut, Settings, Wrench } from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import type { ReactNode } from 'react'

import { useSession } from '@/features/auth/useSession'
import { useLiveConnected } from '@/features/live/useLiveStatus'
import { logout } from '@/services/auth'

interface AppLayoutProps {
  title: string
  children: ReactNode
  /** The console opens its Settings and Tools dialogs; the Logs page does not. */
  onSettings?: () => void
  onTools?: () => void
}

const LINK =
  'inline-flex h-9 items-center gap-2 rounded-control px-2.5 text-body hover:bg-background'
const ICON_BUTTON =
  'inline-flex size-9 items-center justify-center rounded-control text-ink hover:bg-background'

/**
 * The single-page shell: one full-width top bar, no sidebar. Destinations are buttons or dialogs on
 * the console; only Logs is a separate route, and the public status page opens in its own layout.
 */
export function AppLayout({ title, children, onSettings, onTools }: AppLayoutProps) {
  const session = useSession()
  const isConnected = useLiveConnected()
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  async function handleSignOut() {
    await logout()
    queryClient.clear()
    navigate('/login', { replace: true })
  }

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex w-full max-w-[1600px] flex-wrap items-center gap-x-3 gap-y-2 px-3 py-2.5 sm:px-4">
          <Link to="/" className="text-section-title font-semibold text-primary">
            PingMonitor
          </Link>
          <h1 className="text-page-title leading-none">{title}</h1>

          <div className="ml-auto flex flex-wrap items-center justify-end gap-1">
            <span
              className="mr-1 flex items-center gap-1.5 text-label text-muted"
              title={
                isConnected
                  ? 'The live channel is connected'
                  : 'The live channel is reconnecting; values on the page are old'
              }
            >
              <span
                aria-hidden="true"
                className={`size-2 shrink-0 rounded-full ${
                  isConnected ? 'bg-status-up' : 'bg-status-down'
                }`}
              />
              {isConnected ? 'Live' : 'Offline'}
            </span>

            <NavLink
              to="/logs"
              className={({ isActive }) =>
                `${LINK} ${isActive ? 'bg-background font-medium text-primary' : 'text-ink'}`
              }
            >
              <Activity aria-hidden="true" className="size-4" />
              <span className="hidden sm:inline">Logs</span>
            </NavLink>
            <Link to="/view" className={`${LINK} text-ink`}>
              <Eye aria-hidden="true" className="size-4" />
              <span className="hidden sm:inline">Public view</span>
            </Link>
            {onSettings ? (
              <button
                type="button"
                className={`${LINK} text-ink`}
                onClick={onSettings}
                aria-label="Settings"
                title="Settings"
              >
                <Settings aria-hidden="true" className="size-4" />
                <span className="hidden lg:inline">Settings</span>
              </button>
            ) : null}
            {onTools ? (
              <button
                type="button"
                className={`${LINK} text-ink`}
                onClick={onTools}
                aria-label="Tools"
                title="Tools"
              >
                <Wrench aria-hidden="true" className="size-4" />
                <span className="hidden lg:inline">Tools</span>
              </button>
            ) : null}

            <span className="hidden text-label text-muted md:inline">{session.data?.username}</span>
            <button type="button" className={ICON_BUTTON} onClick={handleSignOut} title="Sign out">
              <LogOut aria-hidden="true" className="size-4" />
              <span className="sr-only">Sign out</span>
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-[1600px] flex-1 p-3 sm:p-4 lg:p-5">{children}</main>
    </div>
  )
}
