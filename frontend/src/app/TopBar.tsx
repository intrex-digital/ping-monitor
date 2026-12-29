import {
  Activity,
  Bell,
  BookOpen,
  ChevronDown,
  Eye,
  FileText,
  FolderTree,
  LayoutDashboard,
  LogOut,
  Menu,
  Network,
  Power,
  Settings,
  ShieldCheck,
  Target as TargetIcon,
  Wrench,
  Users,
  X,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useRef, useState, type ReactNode } from 'react'

import { useLiveConnected } from '@/features/live/useLiveStatus'
import { ThemeToggle } from '@/features/theme/ThemeToggle'
import { useSession } from '@/features/auth/useSession'
import { logout } from '@/services/auth'
import { fetchMonitoringStatus, startMonitoring, stopMonitoring } from '@/services/monitoring'

interface Destination {
  to: string
  label: string
  icon: LucideIcon
  end?: boolean
}

interface NavigationGroup {
  id: string
  label: string
  icon: LucideIcon
  destinations: Destination[]
}

const NAVIGATION_GROUPS: NavigationGroup[] = [
  {
    id: 'overview',
    label: 'Overview',
    icon: LayoutDashboard,
    destinations: [
      { to: '/', label: 'Public status', icon: Eye, end: true },
      { to: '/console', label: 'Console', icon: LayoutDashboard },
    ],
  },
  {
    id: 'monitor',
    label: 'Monitor',
    icon: Activity,
    destinations: [
      { to: '/targets', label: 'Targets', icon: TargetIcon },
      { to: '/inventory', label: 'Groups & sites', icon: FolderTree },
      { to: '/alerts', label: 'Alerts', icon: Bell },
      { to: '/reports', label: 'Reports', icon: FileText },
      { to: '/logs', label: 'Logs', icon: Activity },
      { to: '/observability', label: 'Observability', icon: Activity },
    ],
  },
  {
    id: 'manage',
    label: 'Manage',
    icon: Wrench,
    destinations: [
      { to: '/ipam', label: 'IP Address Management', icon: Network },
      { to: '/configuration', label: 'Configuration', icon: Wrench },
      { to: '/topology', label: 'Topology', icon: Network },
      { to: '/automation', label: 'Automation', icon: Settings },
    ],
  },
  {
    id: 'system',
    label: 'System',
    icon: Settings,
    destinations: [
      { to: '/users', label: 'Users', icon: Users },
      { to: '/hardening', label: 'Hardening', icon: ShieldCheck },
      { to: '/settings', label: 'Settings', icon: Settings },
    ],
  },
  {
    id: 'resources',
    label: 'Tools & help',
    icon: BookOpen,
    destinations: [
      { to: '/tools', label: 'Tools', icon: Wrench },
      { to: '/network-utilities', label: 'Network utilities', icon: Network },
      { to: '/docs', label: 'Docs', icon: BookOpen },
    ],
  },
]

interface FrameProps {
  home: string
  right: ReactNode
  sections?: boolean
  navigationGroups?: NavigationGroup[]
}

function isDestinationActive(pathname: string, destination: Destination) {
  if (destination.end) return pathname === destination.to
  return pathname === destination.to || pathname.startsWith(`${destination.to}/`)
}

function DestinationLink({
  destination,
  onNavigate,
}: {
  destination: Destination
  onNavigate: () => void
}) {
  const Icon = destination.icon

  return (
    <NavLink
      to={destination.to}
      end={destination.end}
      onClick={onNavigate}
      className={({ isActive }) =>
        `group flex min-h-10 min-w-0 items-center gap-2.5 rounded-control px-3 py-2 text-body transition-colors ${
          isActive ? 'bg-background font-medium text-primary' : 'text-ink hover:bg-background'
        }`
      }
    >
      {({ isActive }) => (
        <>
          <Icon
            aria-hidden="true"
            className={`size-4 shrink-0 ${isActive ? 'text-primary' : 'text-accent'}`}
          />
          <span className="truncate">{destination.label}</span>
        </>
      )}
    </NavLink>
  )
}

/**
 * The shared header keeps the section links in a small set of interactive groups. Narrow screens
 * use a single expandable navigation panel instead of wrapping every destination into more rows.
 */
function TopBarFrame({
  home,
  right,
  sections = false,
  navigationGroups = NAVIGATION_GROUPS,
}: FrameProps) {
  const [openGroup, setOpenGroup] = useState<string | null>(null)
  const [mobileOpen, setMobileOpen] = useState(false)
  const mobileButtonRef = useRef<HTMLButtonElement>(null)
  const groupButtonRefs = useRef(new Map<string, HTMLButtonElement>())
  const navigationId = useId()
  const location = useLocation()

  useEffect(() => {
    if (!openGroup && !mobileOpen) return

    function closeOnOutsidePointer(event: PointerEvent) {
      if (!(event.target instanceof Element) || !event.target.closest('[data-navigation-menu]')) {
        setOpenGroup(null)
        setMobileOpen(false)
      }
    }

    function closeOnEscape(event: KeyboardEvent) {
      if (event.key !== 'Escape') return
      event.preventDefault()
      if (openGroup) groupButtonRefs.current.get(openGroup)?.focus()
      else mobileButtonRef.current?.focus()
      setOpenGroup(null)
      setMobileOpen(false)
    }

    document.addEventListener('pointerdown', closeOnOutsidePointer)
    document.addEventListener('keydown', closeOnEscape)
    return () => {
      document.removeEventListener('pointerdown', closeOnOutsidePointer)
      document.removeEventListener('keydown', closeOnEscape)
    }
  }, [mobileOpen, openGroup])

  function closeMenus() {
    setOpenGroup(null)
    setMobileOpen(false)
  }

  return (
    <header className="relative z-30 border-b border-border bg-surface">
      <div className="relative mx-auto flex w-full max-w-[1600px] flex-wrap items-center gap-2 px-3 py-2.5 sm:px-4">
        <Link to={home} className="shrink-0 text-page-title font-semibold text-primary">
          PulseMonitor
        </Link>

        {sections ? (
          <nav
            aria-label="Primary navigation"
            data-navigation-menu
            className="hidden min-w-0 flex-1 items-center gap-1 xl:flex"
          >
            {navigationGroups.map((group) => {
              const GroupIcon = group.icon
              const isOpen = openGroup === group.id
              const isActive = group.destinations.some((destination) =>
                isDestinationActive(location.pathname, destination),
              )
              const menuId = `${navigationId}-${group.id}-menu`

              return (
                <div key={group.id} className="relative">
                  <button
                    ref={(node) => {
                      if (node) groupButtonRefs.current.set(group.id, node)
                      else groupButtonRefs.current.delete(group.id)
                    }}
                    type="button"
                    aria-haspopup="true"
                    aria-expanded={isOpen}
                    aria-controls={menuId}
                    data-active={isActive || undefined}
                    onClick={() => {
                      setMobileOpen(false)
                      setOpenGroup((current) => (current === group.id ? null : group.id))
                    }}
                    className={`inline-flex h-10 items-center gap-2 rounded-control border border-transparent px-3 text-body font-medium transition-colors hover:border-border hover:bg-background ${
                      isActive || isOpen ? 'bg-background text-primary' : 'text-ink'
                    }`}
                  >
                    <GroupIcon aria-hidden="true" className="size-4 text-accent" />
                    <span>{group.label}</span>
                    <ChevronDown
                      aria-hidden="true"
                      className={`size-4 text-muted transition-transform ${isOpen ? 'rotate-180' : ''}`}
                    />
                  </button>

                  <div
                    id={menuId}
                    hidden={!isOpen}
                    className={`absolute left-0 top-full z-50 mt-2 w-64 rounded-control border border-border bg-surface p-2 ${
                      group.destinations.length > 4 ? 'sm:w-[30rem]' : ''
                    }`}
                  >
                    <p className="px-3 pb-2 pt-1 text-label font-medium uppercase tracking-wide text-muted">
                      {group.label}
                    </p>
                    <ul
                      className={`grid gap-1 ${
                        group.destinations.length > 4 ? 'grid-cols-2' : 'grid-cols-1'
                      }`}
                    >
                      {group.destinations.map((destination) => (
                        <li key={destination.to}>
                          <DestinationLink destination={destination} onNavigate={closeMenus} />
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              )
            })}
          </nav>
        ) : null}

        <div className="ml-auto flex shrink-0 items-center gap-1.5">
          <ThemeToggle />
          {right}
          {sections ? (
            <button
              ref={mobileButtonRef}
              data-navigation-menu
              type="button"
              className="inline-flex h-9 items-center gap-2 rounded-control border border-border px-2.5 text-body font-medium text-ink hover:bg-background xl:hidden"
              aria-label={mobileOpen ? 'Close navigation menu' : 'Open navigation menu'}
              aria-expanded={mobileOpen}
              aria-controls={`${navigationId}-mobile`}
              onClick={() => {
                setOpenGroup(null)
                setMobileOpen((current) => !current)
              }}
            >
              {mobileOpen ? (
                <X aria-hidden="true" className="size-4" />
              ) : (
                <Menu aria-hidden="true" className="size-4" />
              )}
              <span className="hidden sm:inline">{mobileOpen ? 'Close' : 'Menu'}</span>
            </button>
          ) : null}
        </div>

        {sections ? (
          <nav
            id={`${navigationId}-mobile`}
            aria-label="Mobile navigation"
            data-navigation-menu
            hidden={!mobileOpen}
            className="absolute left-3 right-3 top-full z-50 mt-2 rounded-control border border-border bg-surface p-3 sm:left-4 sm:right-4 xl:hidden"
          >
            <div className="grid max-h-[min(70vh,40rem)] grid-cols-1 gap-4 overflow-y-auto sm:grid-cols-2 xl:grid-cols-3">
              {navigationGroups.map((group) => (
                <section key={group.id} aria-labelledby={`${navigationId}-${group.id}-heading`}>
                  <h2
                    id={`${navigationId}-${group.id}-heading`}
                    className="px-3 pb-1 text-label font-medium uppercase tracking-wide text-muted"
                  >
                    {group.label}
                  </h2>
                  <ul className="grid gap-1">
                    {group.destinations.map((destination) => (
                      <li key={destination.to}>
                        <DestinationLink destination={destination} onNavigate={closeMenus} />
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          </nav>
        ) : null}
      </div>
    </header>
  )
}

/** The signed-in header: grouped navigation, service status, theme and sign out. */
export function AdminTopBar() {
  const isConnected = useLiveConnected()
  const session = useSession()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const navigationGroups =
    session.data?.role && session.data.role !== 'admin'
      ? NAVIGATION_GROUPS.map((group) => ({
          ...group,
          destinations: group.destinations.filter((destination) => destination.to !== '/users'),
        })).filter((group) => group.destinations.length > 0)
      : NAVIGATION_GROUPS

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
  const isServiceOn =
    monitoringStatus.data?.state !== 'stopped' && monitoringStatus.data !== undefined
  const dotClass = monitoringStatus.isError
    ? 'bg-status-warning'
    : !isServiceOn
      ? 'bg-status-down'
      : engineState === 'starting'
        ? 'bg-status-warning'
        : isConnected
          ? 'bg-status-up'
          : 'bg-status-down'
  const label = monitoringStatus.isError
    ? 'Status unavailable'
    : monitoringStatus.isPending
      ? 'Checking'
      : !isServiceOn
        ? 'Service Off'
        : engineState === 'starting'
          ? 'Starting'
          : isConnected
            ? 'Live'
            : 'Offline'
  const title = monitoringStatus.isError
    ? 'Could not load monitoring service status.'
    : !monitoringStatus.data
      ? 'Loading monitoring service status.'
      : !isServiceOn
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
      navigationGroups={navigationGroups}
      right={
        <>
          {monitoringStatus.isError ? (
            <button
              type="button"
              className="text-label text-status-down underline"
              onClick={() => void monitoringStatus.refetch()}
            >
              Retry status
            </button>
          ) : null}
          {toggleService.isError ? (
            <span role="alert" className="text-label text-status-down">
              {toggleService.error instanceof Error
                ? toggleService.error.message
                : 'Could not change monitoring service state.'}
            </span>
          ) : null}
          <button
            type="button"
            className="inline-flex h-9 min-w-10 items-center justify-center gap-1.5 rounded-control border border-border px-2.5 text-label font-medium text-ink hover:bg-background disabled:opacity-60"
            onClick={() => toggleService.mutate(!isServiceOn)}
            disabled={toggleService.isPending || monitoringStatus.isError || !monitoringStatus.data}
            aria-pressed={isServiceOn}
            aria-label={label}
            title={title}
          >
            <span aria-hidden="true" className={`size-2 shrink-0 rounded-full ${dotClass}`} />
            <span aria-hidden="true" className="hidden sm:inline">
              {label}
            </span>
            <Power aria-hidden="true" className="size-3.5 text-muted" />
          </button>
          <button
            type="button"
            className="inline-flex size-9 items-center justify-center rounded-control text-ink hover:bg-background"
            onClick={handleSignOut}
            title="Sign out"
            aria-label="Sign out"
          >
            <LogOut aria-hidden="true" className="size-[18px]" />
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
