import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { GroupMembership, InventoryGroup, InventorySite } from '@/services/inventory'
import type { PublicState } from '@/types/publicStatus'

import { SiteGroupDiagram } from './SiteGroupDiagram'

const sites: InventorySite[] = [
  { id: 1, name: 'Head office', parent_site_id: null, description: null },
  { id: 2, name: 'Branch', parent_site_id: null, description: null },
]

const groups: InventoryGroup[] = [
  { id: 10, name: 'Core network', parent_group_id: null, site_id: 1, description: null },
  { id: 12, name: 'Access layer', parent_group_id: 10, site_id: 1, description: null },
  { id: 11, name: 'Branch devices', parent_group_id: null, site_id: 2, description: null },
]

const memberships: GroupMembership[] = [
  { group_id: 10, target_id: 100 },
  { group_id: 12, target_id: 102 },
  { group_id: 11, target_id: 101 },
]

function target(id: number, name: string, status: PublicState, latency_ms: number | null) {
  return {
    id,
    name,
    host_or_ip: `192.0.2.${id - 99}`,
    status,
    latency_ms,
  }
}

describe('SiteGroupDiagram', () => {
  it('shows only the selected site groups and their live device states', () => {
    render(
      <SiteGroupDiagram
        sites={sites}
        groups={groups}
        targets={[
          target(100, 'Core router', 'up', 42),
          target(101, 'Branch switch', 'down', 150),
          target(102, 'Access switch', 'degraded', 27.4),
        ]}
        memberships={memberships}
        selectedSiteId="1"
        onSiteChange={vi.fn()}
        targetsLoading={false}
      />,
    )

    expect(screen.getByRole('heading', { name: 'Head office' })).toBeInTheDocument()
    expect(screen.getByText('Core network')).toBeInTheDocument()
    expect(screen.getByText('Core router')).toBeInTheDocument()
    expect(screen.getByText('Up')).toBeInTheDocument()
    const latency = screen.getByLabelText('Latency 42 ms')
    const status = screen.getByText('Up')
    expect(latency).toBeInTheDocument()
    expect(latency.compareDocumentPosition(status) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(screen.queryByText('Branch switch')).not.toBeInTheDocument()
    expect(screen.getByText('Access switch')).toBeInTheDocument()
    expect(screen.getByText('27 ms')).toBeInTheDocument()
    expect(screen.getByText('1 up')).toBeInTheDocument()
  })

  it('shows latency beside a down device state', () => {
    render(
      <SiteGroupDiagram
        sites={sites}
        groups={groups}
        targets={[target(101, 'Branch switch', 'down', 150)]}
        memberships={memberships}
        selectedSiteId="2"
        onSiteChange={vi.fn()}
        targetsLoading={false}
      />,
    )

    expect(screen.getByText('Down')).toBeInTheDocument()
    expect(screen.getByText('150 ms')).toBeInTheDocument()
  })

  it('switches to a nested tree view and exposes the active view accessibly', async () => {
    const user = userEvent.setup()
    render(
      <SiteGroupDiagram
        sites={sites}
        groups={groups}
        targets={[
          target(100, 'Core router', 'up', 42),
          target(101, 'Branch switch', 'down', 150),
          target(102, 'Access switch', 'degraded', 27.4),
        ]}
        memberships={memberships}
        selectedSiteId="1"
        onSiteChange={vi.fn()}
        targetsLoading={false}
      />,
    )

    const diagramButton = screen.getByRole('button', { name: 'Site Diagram view' })
    const treeButton = screen.getByRole('button', { name: 'Tree view' })
    expect(diagramButton).toHaveAttribute('aria-pressed', 'true')
    await user.click(treeButton)

    expect(treeButton).toHaveAttribute('aria-pressed', 'true')
    expect(diagramButton).toHaveAttribute('aria-pressed', 'false')
    expect(screen.getByText('Access layer')).toBeInTheDocument()
    expect(screen.getByText('Access switch')).toBeInTheDocument()
    expect(screen.getByText('Degraded')).toBeInTheDocument()
    expect(screen.getByText('27 ms')).toBeInTheDocument()
    expect(screen.queryByText('Branch switch')).not.toBeInTheDocument()
  })

  it('reports site selection changes', () => {
    const onSiteChange = vi.fn()
    render(
      <SiteGroupDiagram
        sites={sites}
        groups={groups}
        targets={[]}
        memberships={[]}
        selectedSiteId=""
        onSiteChange={onSiteChange}
        targetsLoading={false}
      />,
    )

    fireEvent.change(screen.getByRole('combobox', { name: 'Select site to view' }), {
      target: { value: '2' },
    })

    expect(onSiteChange).toHaveBeenCalledWith('2')
  })
})
