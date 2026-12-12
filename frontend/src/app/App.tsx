import { QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'

import { LoginPage } from '@/features/auth/LoginPage'
import { RequireSession } from '@/features/auth/RequireSession'
import { DashboardPage } from '@/features/dashboard/DashboardPage'
import { LogsPage } from '@/features/logs/LogsPage'
import { PublicViewPage } from '@/features/public/PublicViewPage'
import { LiveProvider } from '@/features/live/LiveProvider'

import { queryClient } from './queryClient'
import { SessionExpiryGuard } from './SessionExpiryGuard'

/**
 * One page shell with dialogs, plus two routes: the dedicated Logs screen and the public read-only
 * status page. The old addresses are redirected so a bookmark still lands on the console.
 */
export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <LiveProvider>
        <BrowserRouter>
          <SessionExpiryGuard />
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/view" element={<PublicViewPage />} />
            <Route
              path="/"
              element={
                <RequireSession>
                  <DashboardPage />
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
            <Route path="/hosts" element={<Navigate to="/" replace />} />
            <Route path="/hosts/*" element={<Navigate to="/" replace />} />
            <Route path="/settings" element={<Navigate to="/" replace />} />
            <Route path="/tools" element={<Navigate to="/" replace />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </LiveProvider>
    </QueryClientProvider>
  )
}
