import { QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Suspense, lazy, type ReactNode } from 'react'

import { AppLayout } from '@/app/AppLayout'
import { LoginPage } from '@/features/auth/LoginPage'
import { RequireSession } from '@/features/auth/RequireSession'
import { DashboardPage } from '@/features/dashboard/DashboardPage'
import { PublicViewPage } from '@/features/public/PublicViewPage'
import { SettingsPage } from '@/features/settings/SettingsPage'
import { TargetsPage } from '@/features/targets/TargetsPage'
import { ThemeProvider } from '@/features/theme/ThemeProvider'
import { LiveProvider } from '@/features/live/LiveProvider'

import { queryClient } from './queryClient'
import { SessionExpiryGuard } from './SessionExpiryGuard'

const AlertsPage = lazy(() =>
  import('@/features/alerts/AlertsPage').then((module) => ({ default: module.AlertsPage })),
)
const DocsPage = lazy(() =>
  import('@/features/docs/DocsPage').then((module) => ({ default: module.DocsPage })),
)
const InventoryPage = lazy(() =>
  import('@/features/inventory/InventoryPage').then((module) => ({
    default: module.InventoryPage,
  })),
)
const InventorySiteViewPage = lazy(() =>
  import('@/features/inventory/InventorySiteViewPage').then((module) => ({
    default: module.InventorySiteViewPage,
  })),
)
const IpamPage = lazy(() =>
  import('@/features/ipam/IpamPage').then((module) => ({ default: module.IpamPage })),
)
const LogsPage = lazy(() =>
  import('@/features/history/LogsPage').then((module) => ({ default: module.LogsPage })),
)
const ObservabilityPage = lazy(() =>
  import('@/features/observability/ObservabilityPage').then((module) => ({
    default: module.ObservabilityPage,
  })),
)
const Phase8Page = lazy(() =>
  import('@/features/phase8/Phase8Page').then((module) => ({ default: module.Phase8Page })),
)
const Phase9Page = lazy(() =>
  import('@/features/phase9/Phase9Page').then((module) => ({ default: module.Phase9Page })),
)
const Phase10Page = lazy(() =>
  import('@/features/phase10/Phase10Page').then((module) => ({ default: module.Phase10Page })),
)
const Phase11Page = lazy(() =>
  import('@/features/phase11/Phase11Page').then((module) => ({ default: module.Phase11Page })),
)
const Phase12Page = lazy(() =>
  import('@/features/phase12/Phase12Page').then((module) => ({ default: module.Phase12Page })),
)
const ReportsPage = lazy(() =>
  import('@/features/reports/ReportsPage').then((module) => ({ default: module.ReportsPage })),
)
const ToolsPage = lazy(() =>
  import('@/features/tools/ToolsPage').then((module) => ({ default: module.ToolsPage })),
)
const NetworkUtilitiesPage = lazy(() =>
  import('@/features/tools/NetworkUtilitiesPage').then((module) => ({
    default: module.NetworkUtilitiesPage,
  })),
)

function RouteLoading() {
  return <div className="p-4 text-body text-muted">Loading…</div>
}

/** The live socket only exists behind the session; the public page polls the read-only endpoint. */
function Console({ children }: { children: ReactNode }) {
  return (
    <RequireSession>
      <LiveProvider>{children}</LiveProvider>
    </RequireSession>
  )
}

/**
 * The public status page is the landing page. The console, Logs, Settings and Tools sit behind the
 * session and all share the same top bar; only the console can change a host.
 */
export function App() {
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <SessionExpiryGuard />
          <Suspense fallback={<RouteLoading />}>
            <Routes>
              <Route path="/" element={<PublicViewPage />} />
              <Route path="/view" element={<Navigate to="/" replace />} />
              <Route path="/login" element={<LoginPage />} />
              <Route
                path="/console"
                element={
                  <Console>
                    <DashboardPage />
                  </Console>
                }
              />
              <Route
                path="/logs"
                element={
                  <Console>
                    <LogsPage />
                  </Console>
                }
              />
              <Route
                path="/targets"
                element={
                  <Console>
                    <TargetsPage />
                  </Console>
                }
              />
              <Route
                path="/inventory"
                element={
                  <Console>
                    <InventoryPage />
                  </Console>
                }
              />
              <Route
                path="/inventory/view"
                element={
                  <Console>
                    <InventorySiteViewPage />
                  </Console>
                }
              />
              <Route
                path="/ipam"
                element={
                  <Console>
                    <IpamPage />
                  </Console>
                }
              />
              <Route
                path="/reports"
                element={
                  <Console>
                    <ReportsPage />
                  </Console>
                }
              />
              <Route
                path="/observability"
                element={
                  <Console>
                    <ObservabilityPage />
                  </Console>
                }
              />
              <Route
                path="/configuration"
                element={
                  <Console>
                    <Phase8Page />
                  </Console>
                }
              />
              <Route
                path="/topology"
                element={
                  <Console>
                    <Phase9Page />
                  </Console>
                }
              />
              <Route
                path="/automation"
                element={
                  <Console>
                    <Phase10Page />
                  </Console>
                }
              />
              <Route
                path="/users"
                element={
                  <Console>
                    <Phase11Page />
                  </Console>
                }
              />
              <Route
                path="/hardening"
                element={
                  <Console>
                    <Phase12Page />
                  </Console>
                }
              />
              <Route
                path="/alerts"
                element={
                  <Console>
                    <AlertsPage />
                  </Console>
                }
              />
              <Route
                path="/settings"
                element={
                  <Console>
                    <AppLayout>
                      <SettingsPage />
                    </AppLayout>
                  </Console>
                }
              />
              <Route
                path="/tools"
                element={
                  <Console>
                    <AppLayout>
                      <ToolsPage />
                    </AppLayout>
                  </Console>
                }
              />
              <Route
                path="/network-utilities"
                element={
                  <Console>
                    <NetworkUtilitiesPage />
                  </Console>
                }
              />
              <Route
                path="/docs"
                element={
                  <Console>
                    <DocsPage />
                  </Console>
                }
              />
              <Route path="/hosts" element={<Navigate to="/console" replace />} />
              <Route path="/hosts/*" element={<Navigate to="/console" replace />} />
              <Route path="/dashboard" element={<Navigate to="/console" replace />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </BrowserRouter>
      </QueryClientProvider>
    </ThemeProvider>
  )
}
