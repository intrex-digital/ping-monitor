import { AppLayout } from '@/app/AppLayout'

/** A placeholder until the real dashboard arrives with TASK-025. */
export function DashboardPage() {
  return (
    <AppLayout title="Dashboard">
      <p className="text-body text-muted">
        The live dashboard arrives with TASK-025. Hosts can be managed now.
      </p>
    </AppLayout>
  )
}
