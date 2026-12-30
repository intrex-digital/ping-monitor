import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import { AppLayout } from '@/app/AppLayout'
import { QueryErrors } from '@/components'
import { useTargets } from '@/features/targets/useTargets'
import { InventoryPageSwitcher } from '@/features/inventory/InventoryPageSwitcher'
import { SiteGroupDiagram } from '@/features/inventory/SiteGroupDiagram'
import { fetchGroups, fetchMemberships, fetchSites } from '@/services/inventory'
import type { PublicState } from '@/types/publicStatus'

export function InventorySiteViewPage() {
  const targets = useTargets()
  const groups = useQuery({ queryKey: ['inventory-groups'], queryFn: fetchGroups })
  const sites = useQuery({ queryKey: ['inventory-sites'], queryFn: fetchSites })
  const memberships = useQuery({
    queryKey: ['inventory-memberships'],
    queryFn: fetchMemberships,
  })
  const [selectedSiteId, setSelectedSiteId] = useState('')

  const siteTargets = (targets.data ?? []).map((target) => {
    const status: PublicState = !target.enabled
      ? 'paused'
      : (target.state?.health_state ?? 'unknown')
    const latencyUs = target.state?.last_rtt_us ?? null
    return {
      id: target.id,
      name: target.name,
      host_or_ip: target.host_or_ip,
      status,
      latency_ms: latencyUs === null ? null : latencyUs / 1000,
    }
  })

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h1 className="text-section-title">Site view</h1>
            <p className="text-label text-muted">View sites, groups and their live devices.</p>
          </div>
          <InventoryPageSwitcher />
        </div>
        <QueryErrors
          items={[
            {
              resource: 'targets',
              isError: targets.isError,
              error: targets.error,
              onRetry: () => void targets.refetch(),
            },
            {
              resource: 'device groups',
              isError: groups.isError,
              error: groups.error,
              onRetry: () => void groups.refetch(),
            },
            {
              resource: 'sites',
              isError: sites.isError,
              error: sites.error,
              onRetry: () => void sites.refetch(),
            },
            {
              resource: 'group memberships',
              isError: memberships.isError,
              error: memberships.error,
              onRetry: () => void memberships.refetch(),
            },
          ]}
        />
        <SiteGroupDiagram
          sites={sites.data ?? []}
          groups={groups.data ?? []}
          targets={siteTargets}
          memberships={memberships.data ?? []}
          selectedSiteId={selectedSiteId}
          onSiteChange={setSelectedSiteId}
          targetsLoading={targets.isPending}
        />
      </div>
    </AppLayout>
  )
}
