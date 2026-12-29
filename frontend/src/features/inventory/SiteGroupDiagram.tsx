import { Badge, Card } from '@/components'
import type { TargetSummary } from '@/types/target'

import type { GroupMembership, InventoryGroup, InventorySite } from '@/services/inventory'

interface SiteGroupDiagramProps {
  sites: InventorySite[]
  groups: InventoryGroup[]
  targets: TargetSummary[]
  memberships: GroupMembership[]
  selectedSiteId: string
  onSiteChange: (siteId: string) => void
  targetsLoading: boolean
}

function targetStatus(target: TargetSummary): {
  label: string
  tone: 'up' | 'down' | 'warning' | 'paused' | 'neutral'
} {
  if (!target.enabled) return { label: 'Paused', tone: 'paused' }
  const state = target.state?.health_state
  if (state === 'up') return { label: 'Up', tone: 'up' }
  if (state === 'down') return { label: 'Down', tone: 'down' }
  if (state === 'degraded') return { label: 'Degraded', tone: 'warning' }
  return { label: 'Unknown', tone: 'neutral' }
}

export function SiteGroupDiagram({
  sites,
  groups,
  targets,
  memberships,
  selectedSiteId,
  onSiteChange,
  targetsLoading,
}: SiteGroupDiagramProps) {
  const selectedSite = sites.find((site) => String(site.id) === selectedSiteId)
  const targetById = new Map(targets.map((target) => [target.id, target]))
  const groupsForSite = selectedSite
    ? groups.filter((group) => group.site_id === selectedSite.id)
    : []
  const targetsByGroup = new Map<number, TargetSummary[]>()

  for (const membership of memberships) {
    const target = targetById.get(membership.target_id)
    if (!target) continue
    targetsByGroup.set(membership.group_id, [
      ...(targetsByGroup.get(membership.group_id) ?? []),
      target,
    ])
  }

  const siteTargets = [
    ...new Map(
      groupsForSite.flatMap((group) =>
        (targetsByGroup.get(group.id) ?? []).map((target) => [target.id, target] as const),
      ),
    ).values(),
  ]
  const counts = {
    up: siteTargets.filter((target) => targetStatus(target).tone === 'up').length,
    degraded: siteTargets.filter((target) => targetStatus(target).tone === 'warning').length,
    down: siteTargets.filter((target) => targetStatus(target).tone === 'down').length,
    paused: siteTargets.filter((target) => targetStatus(target).tone === 'paused').length,
    unknown: siteTargets.filter((target) => targetStatus(target).tone === 'neutral').length,
  }

  return (
    <Card>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-subsection-title">Site diagram</h2>
          <p className="text-label text-muted">
            Sites contain groups; groups contain monitored targets.
          </p>
        </div>
        <label className="flex min-w-56 flex-col gap-1 text-label font-medium">
          Select site
          <select
            className="h-9 rounded-control border border-control-border bg-surface px-3 text-body"
            aria-label="Select site for diagram"
            value={selectedSiteId}
            onChange={(event) => onSiteChange(event.target.value)}
          >
            <option value="">Choose a site</option>
            {sites.map((site) => (
              <option key={site.id} value={site.id}>
                {site.name}
              </option>
            ))}
          </select>
        </label>
      </div>

      {!selectedSite ? (
        <p className="mt-4 rounded-control border border-border p-4 text-body text-muted">
          {sites.length === 0
            ? 'Create a site to view its groups and devices here.'
            : 'Choose a site to view its groups and device status.'}
        </p>
      ) : targetsLoading ? (
        <p className="mt-4 text-body text-muted">Loading monitored devices…</p>
      ) : (
        <>
          <Card className="mx-auto mt-5 max-w-xl text-center">
            <h3 className="text-subsection-title">{selectedSite.name}</h3>
            <p className="mt-1 text-label text-muted">Site · {groupsForSite.length} groups</p>
            <div className="mt-3 flex flex-wrap justify-center gap-2">
              <Badge tone="up">{counts.up} up</Badge>
              <Badge tone="warning">{counts.degraded} degraded</Badge>
              <Badge tone="down">{counts.down} down</Badge>
              <Badge tone="neutral">{counts.unknown} unknown</Badge>
              {counts.paused ? <Badge tone="paused">{counts.paused} paused</Badge> : null}
            </div>
          </Card>

          {groupsForSite.length ? (
            <>
              <div aria-hidden="true" className="mx-auto h-5 w-px bg-border" />
              <div
                className={`grid gap-3 border-t border-border pt-5 ${
                  groupsForSite.length === 1 ? 'grid-cols-1' : 'sm:grid-cols-2 xl:grid-cols-3'
                }`}
              >
                {groupsForSite.map((group) => {
                  const groupTargets = targetsByGroup.get(group.id) ?? []
                  return (
                    <section
                      key={group.id}
                      aria-labelledby={`site-diagram-group-${group.id}`}
                      className={`relative rounded-card border border-border bg-background p-3 before:absolute before:-top-5 before:left-1/2 before:h-5 before:border-l before:border-border before:content-[''] ${
                        groupsForSite.length === 1 ? 'mx-auto w-full max-w-xl' : ''
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <h3
                          id={`site-diagram-group-${group.id}`}
                          className="font-semibold text-ink"
                        >
                          {group.name}
                        </h3>
                        <span className="text-label text-muted">
                          {groupTargets.length} {groupTargets.length === 1 ? 'device' : 'devices'}
                        </span>
                      </div>
                      {groupTargets.length ? (
                        <ul className="mt-2 divide-y divide-border">
                          {groupTargets.map((target) => {
                            const status = targetStatus(target)
                            return (
                              <li
                                key={target.id}
                                className="flex flex-wrap items-center justify-between gap-2 py-2"
                              >
                                <span className="min-w-0">
                                  <span className="block truncate text-body">{target.name}</span>
                                  <span className="font-mono text-label text-muted">
                                    {target.host_or_ip}
                                  </span>
                                </span>
                                <Badge tone={status.tone}>{status.label}</Badge>
                              </li>
                            )
                          })}
                        </ul>
                      ) : (
                        <p className="mt-2 text-label text-muted">
                          No targets assigned to this group.
                        </p>
                      )}
                    </section>
                  )
                })}
              </div>
            </>
          ) : (
            <p className="mt-4 rounded-control border border-border p-4 text-body text-muted">
              No groups are assigned to this site yet. Use <strong>Manage</strong> on a group to
              attach it here.
            </p>
          )}
        </>
      )}
    </Card>
  )
}
