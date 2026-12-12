import { Activity, Eye, LayoutDashboard, LogOut, Settings, Wrench } from 'lucide-react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import { useSession } from '@/features/auth/useSession'
import { useLiveConnected } from '@/features/live/useLiveStatus'
import { logout } from '@/services/auth'

interface Destination {
  to: string
  label: string
  icon: typeof Eye
  end?: boolean
}

/** Every page lists the same destinations, so a person can move anywhere from anywhere. */
const DESTINATIONS: Destination[] = [
  { to: '/', label: 'Public', icon: Eye, end: true },
  { to: '/console', label: 'Console', icon: LayoutDashboard },
  { to: '/logs', label: 'Logs', icon: Activity },
  { to: '/settings', label: 'Settings', icon: Settings },
  { to: '/tools', label: 'Tools', icon: Wrench },
]

const LINK =
  'inline-flex h-9 items-center gap-1.5 rounded-control px-2.5 text-body hover:bg-background'

interface FrameProps {
  title: string
  home: string
  right: ReactNode
}

/** The shared header: brand, page title, the same five destinations, and a page-specific action. */
function TopBarFrame({ title, home, right }: FrameProps) {
  return (
    <header className="border-b border-border bg-surface">
      <div className="mx-auto flex w-full max-w-[1600px] flex-wrap items-center gap-x-3 gap-y-2 px-3 py-2.5 sm:px-4">
        <Link to={home} className="text-section-title font-semibold text-primary">
          PingMonitor
        </Link>
        <h1 className="text-page-title leading-none">{title}</h1>

        <nav
          aria-label="Sections"
          className="order-3 flex w-full flex-wrap gap-0.5 sm:order-none sm:ml-2 sm:w-auto"
        >
          {DESTINATIONS.map((destination) => (
            <NavLink
              key={destination.to}
              to={destination.to}
              end={destination.end}
              className={({ isActive }) =>
                `${LINK} ${isActive ? 'bg-background font-medium text-primary' : 'text-ink'}`
              }
            >
              <destination.icon aria-hidden="true" className="size-4" />
              {destination.label}
            </NavLink>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-2">{right}</div>
      </div>
    </header>
  )
}

/** The signed-in header: connection state, account and sign out. */
export function AdminTopBar({ title }: { title: string }) {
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
    <TopBarFrame
      title={title}
      home="/console"
      right={
        <>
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
              className={`size-2 shrink-0 rounded-full ${
                isConnected ? 'bg-status-up' : 'bg-status-down'
              }`}
            />
            {isConnected ? 'Live' : 'Offline'}
          </span>
          <span className="hidden text-label text-muted md:inline">{session.data?.username}</span>
          <button
            type="button"
            className="inline-flex size-9 items-center justify-center rounded-control text-ink hover:bg-background"
            onClick={handleSignOut}
            title="Sign out"
          >
            <LogOut aria-hidden="true" className="size-4" />
            <span className="sr-only">Sign out</span>
          </button>
        </>
      }
    />
  )
}

/** The public header: anyone can read this page, and the console is one button away. */
export function PublicTopBar({ title }: { title: string }) {
  return (
    <TopBarFrame
      title={title}
      home="/"
      right={
        <Link
          to="/console"
          className="inline-flex h-9 items-center rounded-control bg-primary px-3 text-body font-medium text-white hover:bg-primary-hover"
        >
          Go to Console
        </Link>
      }
    />
  )
}
