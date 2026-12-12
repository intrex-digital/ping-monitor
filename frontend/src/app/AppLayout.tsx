import type { ReactNode } from 'react'

import { AdminTopBar } from './TopBar'

interface AppLayoutProps {
  title: string
  children: ReactNode
}

/** The signed-in shell: the shared top bar and a fluid main area. */
export function AppLayout({ title, children }: AppLayoutProps) {
  return (
    <div className="flex min-h-screen flex-col bg-background">
      <AdminTopBar title={title} />
      <main className="mx-auto w-full max-w-[1600px] flex-1 p-3 sm:p-4 lg:p-5">{children}</main>
    </div>
  )
}
