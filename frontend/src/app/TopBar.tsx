import {
  Activity,
  Bell,
  BookOpen,
  Eye,
  FileText,
  FolderTree,
  LayoutDashboard,
  LogOut,
  Network,
  Power,
  Settings,
  Target as TargetIcon,
  Wrench,
  Users,
  ShieldCheck,
} from 'lucide-react'
import { Link, NavLink, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import { useLiveConnected } from '@/features/live/useLiveStatus'
import { ThemeToggle } from '@/features/theme/ThemeToggle'
import { logout } from '@/services/auth'
import { fetchMonitoringStatus, startMonitoring, stopMonitoring } from '@/services/monitoring'

interface Destination {
  to: string
  label: string
  icon: typeof Eye
  end?: boolean
}

/** The signed-in bar lists every section, so a person can move anywhere from anywhere. */
const DESTINATIONS: Destination[] = [
  { to: '/', label: 'Public', icon: Eye, end: true },
  { to: '/console', label: 'Console', icon: LayoutDashboard },
  { to: '/targets', label: 'Targets', icon: TargetIcon },
  { to: '/inventory', label: 'Groups & sites', icon: FolderTree },
  { to: '/alerts', label: 'Alerts', icon: Bell },
  { to: '/reports', label: 'Reports', icon: FileText },
  { to: '/logs', label: 'Logs', icon: Activity },
  { to: '/observability', label: 'Observability', icon: Activity },
  { to: '/configuration', label: 'Configuration', icon: Wrench },
  { to: '/topology', label: 'Topology', icon: Network },
  { to: '/automation', label: 'Automation', icon: Settings },
  { to: '/users', label: 'Users', icon: Users },
  { to: '/hardening', label: 'Hardening', icon: ShieldCheck },
  { to: '/docs', label: 'Docs', icon: BookOpen },
  { to: '/settings', label: 'Settings', icon: Settings },
  { to: '/tools', label: 'Tools', icon: Wrench },
]

const LINK =
  'inline-flex h-9 items-center gap-1.5 rounded-control px-2.5 text-body hover:bg-background'

interface FrameProps {
  home: string
  right: ReactNode
  sections?: boolean
}

/**
 * The shared header. The brand is the page identity; there is no second page name beside it. The
 * signed-in variant adds the section links, the public variant keeps only its one action.
 */
function TopBarFrame({ home, right, sections = false }: FrameProps) {
  return (
    <header className="border-b border-border bg-surface">
      <div className="mx-auto flex w-full max-w-[1600px] flex-wrap items-center gap-x-3 gap-y-2 px-3 py-2.5 sm:px-4">
        <Link to={home} className="text-page-title font-semibold text-primary">
          PulseMonitor
        </Link>

        {sections ? (
          <nav
            aria-label="Sections"
            className="order-3 flex w-full flex-wrap gap-0.5 sm:order-none sm:w-auto"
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
                <destination.icon aria-hidden="true" className="size-[18px] text-accent" />
                {destination.label}
              </NavLink>
            ))}
          </nav>
        ) : null}

        <div className="ml-auto flex items-center gap-2">
          <ThemeToggle />
          {right}
        </div>
      </div>
    </header>
  )
}

/** The signed-in header: section links, service toggle, theme and sign out. */
export function AdminTopBar() {
  const isConnected = useLiveConnected()
  const queryClient = useQueryClient()
  const navigate = useNavigate()

  const monitoringStatus = useQuery({
    queryKey: ['monitoring-status'],
    queryFn: fetchMonitoringStatus,
    refetchInterval: 10_000,
  })

  const toggleService = useMutation({
    mutationFn: (nextOn: boolean) => (nextOn ? startMonitoring() : stopMonitoring()),
    onSuccess: (updated) => {
      queryClient.setQueryData(['monitoring-status'], updated)
    },
  })

  const engineState = monitoringStatus.data?.state
  const isServiceOn = engineState !== 'stopped'
  const dotClass = !isServiceOn
    ? 'bg-status-down'
    : engineState === 'starting'
      ? 'bg-status-warning'
      : isConnected
        ? 'bg-status-up'
        : 'bg-status-down'
  const label = !isServiceOn
    ? 'Service Off'
    : engineState === 'starting'
      ? 'Starting'
      : isConnected
        ? 'Live'
        : 'Offline'
  const title = !isServiceOn
    ? 'Monitoring service is off. Click to turn on.'
    : engineState === 'starting'
      ? 'Monitoring service is starting. Click to turn off.'
      : isConnected
        ? 'Monitoring service is live. Click to turn off.'
        : 'Live channel reconnecting. Click to turn off monitoring service.'

  async function handleSignOut() {
    await logout()
    queryClient.clear()
    navigate('/login', { replace: true })
  }

  return (
    <TopBarFrame
      home="/console"
      sections
      right={
        <>
          <button
            type="button"
            className="inline-flex h-9 items-center gap-1.5 rounded-control border border-border px-2.5 text-label font-medium text-ink hover:bg-background disabled:opacity-60"
            onClick={() => toggleService.mutate(!isServiceOn)}
            disabled={toggleService.isPending}
            aria-pressed={isServiceOn}
            title={title}
          >
            <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${dotClass}`} />
            <span>{label}</span>
            <Power aria-hidden="true" className="size-3.5 text-muted" />
          </button>
          <button
            type="button"
            className="inline-flex size-9 items-center justify-center rounded-control text-ink hover:bg-background"
            onClick={handleSignOut}
            title="Sign out"
          >
            <LogOut aria-hidden="true" className="size-[18px]" />
            <span className="sr-only">Sign out</span>
          </button>
        </>
      }
    />
  )
}

/** The public header: the brand and the single way into the console. */
export function PublicTopBar() {
  return (
    <TopBarFrame
      home="/"
      right={
        <Link
          to="/console"
          className="inline-flex h-9 items-center rounded-control bg-primary px-3 text-body font-medium text-on-primary hover:bg-primary-hover"
        >
          Go to Console
        </Link>
      }
    />
  )
}
