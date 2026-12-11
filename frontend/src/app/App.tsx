import { QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { AppLayout } from '@/app/AppLayout'
import { LoginPage } from '@/features/auth/LoginPage'
import { RequireSession } from '@/features/auth/RequireSession'
import { DashboardPage } from '@/features/dashboard/DashboardPage'
import { HostDetailPage } from '@/features/hosts/HostDetailPage'
import { HostsPage } from '@/features/hosts/HostsPage'
import { LiveProvider } from '@/features/live/LiveProvider'
import { LogsPage } from '@/features/logs/LogsPage'
import { SettingsPage } from '@/features/settings/SettingsPage'
import { ToolsPage } from '@/features/tools/ToolsPage'
import { ImportPage } from '@/features/import/ImportPage'

import { queryClient } from './queryClient'
import { SessionExpiryGuard } from './SessionExpiryGuard'

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <LiveProvider>
        <BrowserRouter>
          <SessionExpiryGuard />
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route
              path="/"
              element={
                <RequireSession>
                  <DashboardPage />
                </RequireSession>
              }
            />
            <Route
              path="/hosts"
              element={
                <RequireSession>
                  <AppLayout title="Hosts">
                    <HostsPage />
                  </AppLayout>
                </RequireSession>
              }
            />
            <Route
              path="/hosts/import"
              element={
                <RequireSession>
                  <AppLayout title="Import hosts">
                    <ImportPage />
                  </AppLayout>
                </RequireSession>
              }
            />
            <Route
              path="/hosts/:id"
              element={
                <RequireSession>
                  <HostDetailPage />
                </RequireSession>
              }
            />
            <Route
              path="/logs"
              element={
                <RequireSession>
                  <LogsPage />
                </RequireSession>
              }
            />
            <Route
              path="/settings"
              element={
                <RequireSession>
                  <SettingsPage />
                </RequireSession>
              }
            />
            <Route
              path="/tools"
              element={
                <RequireSession>
                  <ToolsPage />
                </RequireSession>
              }
            />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </LiveProvider>
    </QueryClientProvider>
  )
}
