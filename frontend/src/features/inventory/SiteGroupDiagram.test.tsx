import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import type { GroupMembership, InventoryGroup, InventorySite } from '@/services/inventory'
import type { HealthState, TargetSummary } from '@/types/target'

import { SiteGroupDiagram } from './SiteGroupDiagram'

const sites: InventorySite[] = [
  { id: 1, name: 'Head office', parent_site_id: null, description: null },
  { id: 2, name: 'Branch', parent_site_id: null, description: null },
]

const groups: InventoryGroup[] = [
  { id: 10, name: 'Core network', parent_group_id: null, site_id: 1, description: null },
  { id: 11, name: 'Branch devices', parent_group_id: null, site_id: 2, description: null },
]

const memberships: GroupMembership[] = [
  { group_id: 10, target_id: 100 },
  { group_id: 11, target_id: 101 },
]

function target(id: number, name: string, health: HealthState): TargetSummary {
  const timestamp = '2026-12-30T00:00:00Z'
  return {
    id,
    name,
    host_or_ip: `192.0.2.${id - 99}`,
    site: null,
    site_id: null,
    notes: null,
    subnet: null,
    tags_json: {},
    protocol: 'icmp',
    port: null,
    interval_ms: 5000,
    timeout_ms: 1000,
    payload_bytes: 56,
    df_flag: false,
    dscp: 0,
    dns_check_enabled: false,
    auto_trace_profile: 'default',
    alert_overrides_json: {},
    enabled: true,
    created_at: timestamp,
    updated_at: timestamp,
    state: {
      health_state: health,
      state_since: timestamp,
      last_rtt_us: null,
      current_loss_streak: 0,
      flap_count_1h: 0,
      last_sample_at: timestamp,
      updated_at: timestamp,
    },
    loss_10m: null,
    firing_incidents: 0,
    highest_severity: null,
  }
}

describe('SiteGroupDiagram', () => {
  it('shows only the selected site groups and their live device states', () => {
    render(
      <SiteGroupDiagram
        sites={sites}
        groups={groups}
        targets={[target(100, 'Core router', 'up'), target(101, 'Branch switch', 'down')]}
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
    expect(screen.queryByText('Branch switch')).not.toBeInTheDocument()
    expect(screen.getByText('1 up')).toBeInTheDocument()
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

    fireEvent.change(screen.getByRole('combobox', { name: 'Select site for diagram' }), {
      target: { value: '2' },
    })

    expect(onSiteChange).toHaveBeenCalledWith('2')
  })
})
