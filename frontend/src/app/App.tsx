import { QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import type { ReactNode } from 'react'

import { AppLayout } from '@/app/AppLayout'
import { AlertsPage } from '@/features/alerts/AlertsPage'
import { LoginPage } from '@/features/auth/LoginPage'
import { RequireSession } from '@/features/auth/RequireSession'
import { DashboardPage } from '@/features/dashboard/DashboardPage'
import { DocsPage } from '@/features/docs/DocsPage'
import { InventoryPage } from '@/features/inventory/InventoryPage'
import { LogsPage } from '@/features/history/LogsPage'
import { ObservabilityPage } from '@/features/observability/ObservabilityPage'
import { Phase8Page } from '@/features/phase8/Phase8Page'
import { Phase9Page } from '@/features/phase9/Phase9Page'
import { Phase10Page } from '@/features/phase10/Phase10Page'
import { Phase11Page } from '@/features/phase11/Phase11Page'
import { Phase12Page } from '@/features/phase12/Phase12Page'
import { PublicViewPage } from '@/features/public/PublicViewPage'
import { ReportsPage } from '@/features/reports/ReportsPage'
import { SettingsPage } from '@/features/settings/SettingsPage'
import { TargetsPage } from '@/features/targets/TargetsPage'
import { ThemeProvider } from '@/features/theme/ThemeProvider'
import { ToolsPage } from '@/features/tools/ToolsPage'
import { LiveProvider } from '@/features/live/LiveProvider'

import { queryClient } from './queryClient'
import { SessionExpiryGuard } from './SessionExpiryGuard'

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
        </BrowserRouter>
      </QueryClientProvider>
    </ThemeProvider>
  )
}
