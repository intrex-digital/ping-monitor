import { useState } from 'react'
import type { ReactNode } from 'react'
import { ListTree, Network } from 'lucide-react'

import { Badge, Button, Card } from '@/components'
import type { PublicState } from '@/types/publicStatus'
import { formatLatency } from '@/utils/format'

interface SiteViewSite {
  id: number
  name: string
  parent_site_id?: number | null
}

interface SiteViewGroup {
  id: number
  name: string
  parent_group_id?: number | null
  site_id: number | null
}

interface SiteViewTarget {
  id: number
  name: string
  status: PublicState
  latency_ms: number | null
  host_or_ip?: string | null
}

interface SiteViewMembership {
  target_id: number
  group_id: number
}

interface SiteGroupDiagramProps {
  sites: readonly SiteViewSite[]
  groups: readonly SiteViewGroup[]
  targets: readonly SiteViewTarget[]
  memberships: readonly SiteViewMembership[]
  selectedSiteId: string
  onSiteChange: (siteId: string) => void
  targetsLoading: boolean
  emptySitesMessage?: string
}

function targetStatus(target: SiteViewTarget): {
  label: string
  tone: 'up' | 'down' | 'warning' | 'paused' | 'neutral'
} {
  if (target.status === 'up') return { label: 'Up', tone: 'up' }
  if (target.status === 'down') return { label: 'Down', tone: 'down' }
  if (target.status === 'degraded') return { label: 'Degraded', tone: 'warning' }
  if (target.status === 'paused') return { label: 'Paused', tone: 'paused' }
  return { label: 'Unknown', tone: 'neutral' }
}

function TargetRow({ target }: { target: SiteViewTarget }) {
  const status = targetStatus(target)
  const latency = formatLatency(target.latency_ms)

  return (
    <li className="flex flex-wrap items-center justify-between gap-2 py-2">
      <span className="min-w-0">
        <span className="block truncate text-body">{target.name}</span>
        {target.host_or_ip ? (
          <span className="font-mono text-label text-muted">{target.host_or_ip}</span>
        ) : null}
      </span>
      <span className="flex shrink-0 items-center gap-2">
        <Badge tone={status.tone}>{status.label}</Badge>
        <span
          aria-label={`Latency ${latency}`}
          className="text-label tabular-nums text-muted"
          title="Latency"
        >
          {latency}
        </span>
      </span>
    </li>
  )
}

function SiteGroupTreeNode({
  group,
  childrenByParent,
  targetsByGroup,
}: {
  group: SiteViewGroup
  childrenByParent: Map<number, SiteViewGroup[]>
  targetsByGroup: Map<number, SiteViewTarget[]>
}): ReactNode {
  const groupTargets = targetsByGroup.get(group.id) ?? []
  const childGroups = childrenByParent.get(group.id) ?? []

  return (
    <li key={group.id} className="py-1">
      <details open>
        <summary className="flex cursor-pointer list-inside list-disc items-center justify-between gap-3 rounded-control px-2 py-2 text-body hover:bg-background">
          <span className="font-medium">{group.name}</span>
          <span className="text-label text-muted">
            {groupTargets.length} {groupTargets.length === 1 ? 'device' : 'devices'}
          </span>
        </summary>
        {groupTargets.length ? (
          <ul className="ml-4 divide-y divide-border border-l border-border pl-3">
            {groupTargets.map((target) => (
              <TargetRow key={target.id} target={target} />
            ))}
          </ul>
        ) : (
          <p className="ml-6 py-2 text-label text-muted">No targets assigned to this group.</p>
        )}
        {childGroups.length ? (
          <ul className="ml-4 border-l border-border pl-3">
            {childGroups.map((child) => (
              <SiteGroupTreeNode
                key={child.id}
                group={child}
                childrenByParent={childrenByParent}
                targetsByGroup={targetsByGroup}
              />
            ))}
          </ul>
        ) : null}
      </details>
    </li>
  )
}

export function SiteGroupDiagram({
  sites,
  groups,
  targets,
  memberships,
  selectedSiteId,
  onSiteChange,
  targetsLoading,
  emptySitesMessage = 'Create a site to view its groups and devices here.',
}: SiteGroupDiagramProps) {
  const [view, setView] = useState<'diagram' | 'tree'>('diagram')
  const selectedSite = sites.find((site) => String(site.id) === selectedSiteId)
  const targetById = new Map(targets.map((target) => [target.id, target]))
  const groupsForSite = selectedSite
    ? groups.filter((group) => group.site_id === selectedSite.id)
    : []
  const targetsByGroup = new Map<number, SiteViewTarget[]>()

  for (const membership of memberships) {
    const target = targetById.get(membership.target_id)
    if (!target) continue
    targetsByGroup.set(membership.group_id, [
      ...(targetsByGroup.get(membership.group_id) ?? []),
      target,
    ])
  }

  const groupIds = new Set(groupsForSite.map((group) => group.id))
  const childrenByParent = new Map<number, SiteViewGroup[]>()
  const rootGroups: SiteViewGroup[] = []
  for (const group of groupsForSite) {
    const parentId = group.parent_group_id
    if (parentId === null || parentId === undefined || !groupIds.has(parentId)) {
      rootGroups.push(group)
      continue
    }
    childrenByParent.set(parentId, [...(childrenByParent.get(parentId) ?? []), group])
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
          <h2 className="text-subsection-title">Site view</h2>
          <p className="text-label text-muted">
            Sites contain groups; groups contain monitored targets.
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <div role="group" aria-label="Site view options" className="flex gap-2">
            <Button
              variant={view === 'diagram' ? 'primary' : 'secondary'}
              aria-label="Site Diagram view"
              aria-pressed={view === 'diagram'}
              title="Site Diagram"
              onClick={() => setView('diagram')}
            >
              <Network aria-hidden="true" className="size-4" />
            </Button>
            <Button
              variant={view === 'tree' ? 'primary' : 'secondary'}
              aria-label="Tree view"
              aria-pressed={view === 'tree'}
              title="Tree View"
              onClick={() => setView('tree')}
            >
              <ListTree aria-hidden="true" className="size-4" />
            </Button>
          </div>
          <label className="flex min-w-56 flex-col gap-1 text-label font-medium">
            Select site
            <select
              className="h-9 rounded-control border border-control-border bg-surface px-3 text-body"
              aria-label="Select site to view"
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
      </div>

      {!selectedSite ? (
        <p className="mt-4 rounded-control border border-border p-4 text-body text-muted">
          {sites.length === 0
            ? emptySitesMessage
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

          {view === 'tree' ? (
            groupsForSite.length ? (
              <ul className="mt-4 rounded-card border border-border p-3">
                <li>
                  <details open>
                    <summary className="flex cursor-pointer list-inside list-disc items-center justify-between gap-3 rounded-control px-2 py-2 text-body hover:bg-background">
                      <span className="font-semibold">{selectedSite.name}</span>
                      <span className="text-label text-muted">
                        {groupsForSite.length} {groupsForSite.length === 1 ? 'group' : 'groups'} ·{' '}
                        {siteTargets.length} {siteTargets.length === 1 ? 'device' : 'devices'}
                      </span>
                    </summary>
                    <ul className="ml-4 border-l border-border pl-3">
                      {rootGroups.map((group) => (
                        <SiteGroupTreeNode
                          key={group.id}
                          group={group}
                          childrenByParent={childrenByParent}
                          targetsByGroup={targetsByGroup}
                        />
                      ))}
                    </ul>
                  </details>
                </li>
              </ul>
            ) : (
              <p className="mt-4 rounded-control border border-border p-4 text-body text-muted">
                No groups are assigned to this site yet. Use <strong>Manage</strong> on a group to
                attach it here.
              </p>
            )
          ) : groupsForSite.length ? (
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
                          {groupTargets.map((target) => (
                            <TargetRow key={target.id} target={target} />
                          ))}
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
