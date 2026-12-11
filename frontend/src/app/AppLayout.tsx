import {
  Activity,
  FileUp,
  LayoutDashboard,
  ListOrdered,
  LogOut,
  Menu,
  Settings,
  Wrench,
} from 'lucide-react'
import { useState } from 'react'
import type { ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { NavLink, useNavigate } from 'react-router-dom'

import { Button } from '@/components'
import { useSession } from '@/features/auth/useSession'
import { useLiveConnected } from '@/features/live/useLiveStatus'
import { logout } from '@/services/auth'
import { cn } from '@/lib/cn'

interface Destination {
  to: string
  label: string
  icon: typeof LayoutDashboard
}

const DESTINATIONS: Destination[] = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/hosts', label: 'Hosts', icon: ListOrdered },
  { to: '/hosts/import', label: 'Import', icon: FileUp },
  { to: '/logs', label: 'Logs', icon: Activity },
  { to: '/tools', label: 'Tools', icon: Wrench },
  { to: '/settings', label: 'Settings', icon: Settings },
]

interface AppLayoutProps {
  title: string
  children: ReactNode
}

/**
 * The shell every signed-in screen sits in: a sidebar of destinations and a top bar with the page
 * title and the account.
 *
 * Below 768px the sidebar becomes a menu the top bar opens; from 768 to 1199 it is icons only; from
 * 1200 it shows the words too (DESIGN.md).
 */
export function AppLayout({ title, children }: AppLayoutProps) {
  const session = useSession()
  const isConnected = useLiveConnected()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [isMenuOpen, setMenuOpen] = useState(false)

  async function handleSignOut() {
    await logout()
    queryClient.clear()
    navigate('/login', { replace: true })
  }

  return (
    <div className="flex min-h-screen bg-background">
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-20 flex w-60 flex-col border-r border-border bg-surface p-3',
          'transition-transform md:static md:w-16 md:translate-x-0 xl:w-60',
          isMenuOpen ? 'translate-x-0' : '-translate-x-full',
        )}
        aria-label="Sections"
      >
        <p className="mb-4 hidden px-2 text-section-title xl:block">PingMonitor</p>
        <nav className="flex flex-col gap-1">
          {DESTINATIONS.map((destination) => (
            <NavLink
              key={destination.to}
              to={destination.to}
              end={destination.to === '/'}
              onClick={() => setMenuOpen(false)}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 rounded-control px-2 py-2 text-body',
                  isActive
                    ? 'bg-background font-medium text-primary'
                    : 'text-ink hover:bg-background',
                )
              }
            >
              <destination.icon aria-hidden="true" className="size-5 shrink-0" />
              <span className="md:hidden xl:inline">{destination.label}</span>
            </NavLink>
          ))}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-border bg-surface px-4 py-3">
          <div className="flex items-center gap-2">
            <button
              type="button"
              className="rounded-control p-1 hover:bg-background md:hidden"
              onClick={() => setMenuOpen((open) => !open)}
              aria-label="Show sections"
              aria-expanded={isMenuOpen}
            >
              <Menu aria-hidden="true" className="size-5" />
            </button>
            <h1 className="text-page-title">{title}</h1>
          </div>
          <div className="flex items-center gap-3">
            <span
              className="flex items-center gap-1.5 text-label text-muted"
              title={
                isConnected
                  ? 'The live channel is connected'
                  : 'The live channel is reconnecting; values on the page are old'
              }
            >
              <span
                aria-hidden="true"
                className={cn(
                  'size-2 shrink-0 rounded-full',
                  isConnected ? 'bg-status-up' : 'bg-status-down',
                )}
              />
              {isConnected ? 'Live' : 'Offline'}
            </span>
            <span className="text-label text-muted">{session.data?.username}</span>
            <Button variant="ghost" onClick={handleSignOut}>
              <LogOut aria-hidden="true" className="size-4" />
              Sign out
            </Button>
          </div>
        </header>

        <main className="flex-1 p-4">{children}</main>
      </div>
    </div>
  )
}
