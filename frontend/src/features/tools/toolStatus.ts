import type { BadgeTone } from '@/components'

export interface StatusLabel {
  label: string
  tone: BadgeTone
}

const STATUS_LABELS: Record<string, StatusLabel> = {
  IP_SUCCESS: { label: 'Reply', tone: 'up' },
  IP_TTL_EXPIRED_TRANSIT: { label: 'TTL expired (router)', tone: 'neutral' },
  IP_TTL_EXPIRED_REASSEMBLY: { label: 'TTL expired (reassembly)', tone: 'neutral' },
  IP_REQ_TIMED_OUT: { label: 'No reply', tone: 'warning' },
  IP_DEST_HOST_UNREACHABLE: { label: 'Host unreachable', tone: 'down' },
  IP_DEST_NET_UNREACHABLE: { label: 'Network unreachable', tone: 'down' },
  IP_DEST_PORT_UNREACHABLE: { label: 'Port unreachable', tone: 'down' },
  IP_DEST_PROHIBITED: { label: 'Filtered by policy', tone: 'down' },
  IP_BAD_DESTINATION: { label: 'Bad destination', tone: 'down' },
  IP_GENERAL_FAILURE: { label: 'ICMP failure', tone: 'down' },
  IP_PACKET_TOO_BIG: { label: 'Packet too big / fragmentation needed', tone: 'warning' },
  IP_SOURCE_QUENCH: { label: 'Source quench', tone: 'warning' },
  IP_PARAM_PROBLEM: { label: 'Parameter problem', tone: 'warning' },
}

export function statusLabel(statusText: string | null | undefined, outcome?: string): StatusLabel {
  if (statusText && STATUS_LABELS[statusText]) {
    return STATUS_LABELS[statusText]
  }
  if (outcome === 'reply') return { label: 'Reply', tone: 'up' }
  if (outcome === 'timeout') return { label: 'No reply', tone: 'warning' }
  if (outcome === 'hop') return { label: 'Router hop', tone: 'neutral' }
  if (outcome === 'error') return { label: 'Error', tone: 'down' }
  if (!statusText) return { label: '-', tone: 'neutral' }
  return {
    label: statusText.replace(/^IP_/, '').replaceAll('_', ' ').toLowerCase(),
    tone: 'neutral',
  }
}

export function hopStatusLabel(statuses: readonly string[] | null | undefined): StatusLabel {
  if (!statuses?.length) return { label: '-', tone: 'neutral' }
  return statusLabel(statuses[0])
}
