import type { ReactNode } from 'react'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { TargetsPage } from './TargetsPage'

const useTargetsMock = vi.hoisted(() => vi.fn())
const useDeleteTargetMock = vi.hoisted(() => vi.fn())

vi.mock('@/app/AppLayout', () => ({
  AppLayout: ({ children }: { children: ReactNode }) => <>{children}</>,
}))

vi.mock('./useTargets', () => ({
  useTargets: useTargetsMock,
  useDeleteTarget: useDeleteTargetMock,
}))

describe('TargetsPage', () => {
  beforeEach(() => {
    useTargetsMock.mockReturnValue({
      data: [
        {
          id: 1,
          name: 'Console-only router',
          host_or_ip: '192.0.2.1',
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
          show_in_target_list: false,
          enabled: true,
          created_at: '',
          updated_at: '',
          state: null,
          loss_10m: null,
          firing_incidents: 0,
          highest_severity: null,
        },
        {
          id: 2,
          name: 'Explicit target',
          host_or_ip: '192.0.2.2',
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
          show_in_target_list: true,
          enabled: true,
          created_at: '',
          updated_at: '',
          state: null,
          loss_10m: null,
          firing_incidents: 0,
          highest_severity: null,
        },
      ],
      isPending: false,
      isError: false,
      isSuccess: true,
      refetch: vi.fn(),
    })
    useDeleteTargetMock.mockReturnValue({ mutateAsync: vi.fn(), isPending: false })
  })

  it('shows only targets explicitly added to the Targets list', () => {
    render(
      <MemoryRouter>
        <TargetsPage />
      </MemoryRouter>,
    )

    expect(screen.getByText('Explicit target')).toBeInTheDocument()
    expect(screen.queryByText('Console-only router')).not.toBeInTheDocument()
  })
})
