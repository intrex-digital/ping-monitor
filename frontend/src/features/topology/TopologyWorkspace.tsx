import {
  Activity,
  AlignHorizontalDistributeCenter,
  AlignVerticalDistributeCenter,
  AppWindow,
  Box,
  Check,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Cloud,
  Download,
  Focus,
  HardDrive,
  History,
  Layers3,
  Link2,
  ListFilter,
  LocateFixed,
  Lock,
  Maximize2,
  Minus,
  Network,
  PanelRightClose,
  Plus,
  Redo2,
  Router,
  Save,
  Search,
  Server,
  Shield,
  SlidersHorizontal,
  Smartphone,
  Undo2,
  Upload,
  Wifi,
  X,
  Zap,
} from 'lucide-react'
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { AppLayout } from '@/app/AppLayout'
import { useTargets } from '@/features/targets/useTargets'
import {
  fetchTopology,
  saveTopologyEdge,
  saveTopologyNode,
  type TopologyEdge,
  type TopologyNode,
} from '@/services/phase9'
import type { TargetSummary } from '@/types/target'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

type ViewMode = 'physical' | 'vlan' | 'subnet'
type LabelDensity = 'name' | 'ip' | 'full' | 'compact'
type DeviceKind =
  | 'router'
  | 'switch'
  | 'firewall'
  | 'wireless'
  | 'server'
  | 'storage'
  | 'endpoint'
  | 'vpn'
  | 'cloud'
  | 'generic'
type Selection = { kind: 'device'; id: number } | { kind: 'link'; id: string } | null

interface CanvasNode {
  id: number
  targetId: number
  label: string
  ip: string
  role: string
  site: string
  kind: DeviceKind
  status: 'up' | 'degraded' | 'down' | 'planned'
  x: number
  y: number
  zone: string
}

interface CanvasLink {
  id: string
  source: number
  target: number
  kind: string
  label: string
  style: 'solid' | 'dashed' | 'dotted' | 'double'
  color: string
  speed: string
  vlan: string
  status: 'up' | 'warning' | 'down'
}

const ZONES = [
  { id: 'core', label: 'Core', x: 430, y: 120, w: 570, h: 230, color: '#4f46e5' },
  { id: 'dmz', label: 'DMZ', x: 1080, y: 120, w: 360, h: 230, color: '#b45309' },
  { id: 'access', label: 'Access', x: 270, y: 470, w: 820, h: 300, color: '#15803d' },
]

const KIND_ICONS: Record<DeviceKind, typeof Router> = {
  router: Router,
  switch: Network,
  firewall: Shield,
  wireless: Wifi,
  server: Server,
  storage: HardDrive,
  endpoint: Smartphone,
  vpn: Lock,
  cloud: Cloud,
  generic: Box,
}

function inferKind(target: TargetSummary): DeviceKind {
  const value = `${String(target.tags_json.device_type ?? '')} ${target.name}`.toLowerCase()
  if (value.includes('firewall') || value.includes('palo') || value.includes('forti'))
    return 'firewall'
  if (value.includes('router') || value.includes('gateway')) return 'router'
  if (value.includes('switch') || value.includes('core')) return 'switch'
  if (value.includes('wireless') || value.includes('access point') || value.includes('ap'))
    return 'wireless'
  if (value.includes('storage') || value.includes('nas')) return 'storage'
  if (value.includes('server') || value.includes('linux') || value.includes('windows'))
    return 'server'
  if (value.includes('vpn')) return 'vpn'
  if (value.includes('cloud') || value.includes('wan')) return 'cloud'
  if (value.includes('workstation') || value.includes('endpoint')) return 'endpoint'
  return 'generic'
}

function inferRole(target: TargetSummary): string {
  return String(target.tags_json.role ?? target.tags_json.device_role ?? 'Target')
}

function nodeFromTopology(node: TopologyNode, target?: TargetSummary): CanvasNode {
  return {
    id: node.id,
    targetId: node.target_id,
    label: node.label,
    ip: target?.host_or_ip ?? '',
    role: target ? inferRole(target) : 'Target',
    site: target?.site ?? 'Unassigned',
    kind: target ? inferKind(target) : 'generic',
    status:
      node.health_state === 'down' ? 'down' : node.health_state === 'degraded' ? 'degraded' : 'up',
    x: node.layout_x + 120,
    y: node.layout_y + 80,
    zone: target?.site ? target.site.toLowerCase().replaceAll(' ', '-') : 'core',
  }
}

function linkFromTopology(edge: TopologyEdge): CanvasLink {
  return {
    id: `edge-${edge.id}`,
    source: edge.source_target_id,
    target: edge.target_target_id,
    kind: edge.kind === 'dependency' ? 'Ethernet' : edge.kind,
    label: edge.kind === 'dependency' ? 'Dependency' : edge.kind,
    style: 'solid',
    color: '#64748b',
    speed: '1 Gbps',
    vlan: '',
    status: 'up',
  }
}

function statusColor(status: CanvasNode['status']) {
  if (status === 'up') return '#15803d'
  if (status === 'degraded') return '#b45309'
  if (status === 'down') return '#b91c1c'
  return '#64748b'
}

function DeviceIcon({ kind, size = 20 }: { kind: DeviceKind; size?: number }) {
  const Icon = KIND_ICONS[kind]
  return <Icon size={size} strokeWidth={1.8} />
}

function IconButton({
  label,
  children,
  onClick,
  active = false,
}: {
  label: string
  children: React.ReactNode
  onClick?: () => void
  active?: boolean
}) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      onClick={onClick}
      className={`inline-flex h-8 w-8 items-center justify-center rounded-control border text-label ${
        active
          ? 'border-primary bg-primary text-on-primary'
          : 'border-control-border bg-surface text-ink hover:bg-background'
      }`}
    >
      {children}
    </button>
  )
}

export function TopologyWorkspace() {
  const targets = useTargets()
  const topology = useQuery({ queryKey: ['topology'], queryFn: fetchTopology })
  const client = useQueryClient()
  const [nodes, setNodes] = useState<CanvasNode[]>([])
  const [links, setLinks] = useState<CanvasLink[]>([])
  const [selection, setSelection] = useState<Selection>(null)
  const [selectedIds, setSelectedIds] = useState<number[]>([])
  const [viewMode, setViewMode] = useState<ViewMode>('physical')
  const [labelDensity, setLabelDensity] = useState<LabelDensity>('ip')
  const [search, setSearch] = useState('')
  const [inventoryOpen, setInventoryOpen] = useState(true)
  const [inspectorOpen, setInspectorOpen] = useState(true)
  const [zoom, setZoom] = useState(0.82)
  const [pan, setPan] = useState({ x: 20, y: 20 })
  const [connectMode, setConnectMode] = useState(false)
  const [connectSource, setConnectSource] = useState<number | null>(null)
  const [history, setHistory] = useState<string[]>([])
  const [historyIndex, setHistoryIndex] = useState(-1)
  const [saved, setSaved] = useState(true)
  const [issuesOpen, setIssuesOpen] = useState(false)
  const [filter, setFilter] = useState('all')
  const canvasRef = useRef<SVGSVGElement>(null)
  const dragRef = useRef<{ id: number; dx: number; dy: number } | null>(null)
  const panRef = useRef<{ x: number; y: number } | null>(null)
  const nextIdRef = useRef(100000)

  useEffect(() => {
    if (!topology.data) return
    const targetMap = new Map((targets.data ?? []).map((target) => [target.id, target]))
    const frame = requestAnimationFrame(() => {
      setNodes(
        topology.data?.nodes.map((node) => nodeFromTopology(node, targetMap.get(node.target_id))) ??
          [],
      )
      setLinks(topology.data?.edges.map(linkFromTopology) ?? [])
    })
    return () => cancelAnimationFrame(frame)
  }, [topology.data, targets.data])

  const targetMap = useMemo(
    () => new Map((targets.data ?? []).map((target) => [target.id, target])),
    [targets.data],
  )
  const placedTargetIds = useMemo(() => new Set(nodes.map((node) => node.targetId)), [nodes])
  const inventory = useMemo(() => {
    const query = search.trim().toLowerCase()
    return (targets.data ?? []).filter((target) => {
      const matchesQuery =
        !query ||
        target.name.toLowerCase().includes(query) ||
        target.host_or_ip.toLowerCase().includes(query) ||
        (target.site ?? '').toLowerCase().includes(query)
      const matchesFilter =
        filter === 'all' ||
        (filter === 'placed' && placedTargetIds.has(target.id)) ||
        (filter === 'unplaced' && !placedTargetIds.has(target.id)) ||
        (filter === 'down' && target.state?.health_state === 'down') ||
        (filter === 'degraded' && target.state?.health_state === 'degraded')
      return matchesQuery && matchesFilter
    })
  }, [filter, placedTargetIds, search, targets.data])

  const nodeMutation = useMutation({
    mutationFn: saveTopologyNode,
    onSuccess: () => void client.invalidateQueries({ queryKey: ['topology'] }),
  })
  const edgeMutation = useMutation({
    mutationFn: saveTopologyEdge,
    onSuccess: () => void client.invalidateQueries({ queryKey: ['topology'] }),
  })

  const issues = useMemo(() => {
    const duplicateIps = new Map<string, number[]>()
    nodes.forEach((node) => {
      if (!node.ip) return
      duplicateIps.set(node.ip, [...(duplicateIps.get(node.ip) ?? []), node.id])
    })
    const result: Array<{ id: string; label: string; nodeId?: number; linkId?: string }> = []
    duplicateIps.forEach((ids, ip) => {
      if (ids.length > 1)
        result.push({ id: `ip-${ip}`, label: `Duplicate IP ${ip}`, nodeId: ids[0] })
    })
    nodes.forEach((node) => {
      if (node.status === 'down')
        result.push({ id: `down-${node.id}`, label: `${node.label} is down`, nodeId: node.id })
      const degree = links.filter(
        (link) => link.source === node.targetId || link.target === node.targetId,
      ).length
      if (degree === 0 && ['router', 'switch', 'firewall'].includes(node.kind)) {
        result.push({
          id: `isolated-${node.id}`,
          label: `${node.label} has no links`,
          nodeId: node.id,
        })
      }
    })
    links.forEach((link) => {
      if (link.status === 'warning')
        result.push({ id: `link-${link.id}`, label: `${link.label} degraded`, linkId: link.id })
    })
    return result
  }, [links, nodes])

  function snapshot() {
    const next = JSON.stringify({ nodes, links })
    setHistory((current) => [...current.slice(0, historyIndex + 1), next])
    setHistoryIndex((current) => current + 1)
    setSaved(false)
  }

  function undo() {
    if (historyIndex <= 0) return
    const snapshot = history[historyIndex - 1]
    if (!snapshot) return
    const next = JSON.parse(snapshot) as { nodes: CanvasNode[]; links: CanvasLink[] }
    setNodes(next.nodes)
    setLinks(next.links)
    setHistoryIndex((current) => current - 1)
  }

  function redo() {
    if (historyIndex >= history.length - 1) return
    const snapshot = history[historyIndex + 1]
    if (!snapshot) return
    const next = JSON.parse(snapshot) as { nodes: CanvasNode[]; links: CanvasLink[] }
    setNodes(next.nodes)
    setLinks(next.links)
    setHistoryIndex((current) => current + 1)
  }

  function placeTarget(target: TargetSummary, x = 620, y = 300) {
    if (placedTargetIds.has(target.id)) return
    const node: CanvasNode = {
      id: nextIdRef.current++,
      targetId: target.id,
      label: target.name,
      ip: target.host_or_ip,
      role: inferRole(target),
      site: target.site ?? 'Unassigned',
      kind: inferKind(target),
      status:
        target.state?.health_state === 'down'
          ? 'down'
          : target.state?.health_state === 'degraded'
            ? 'degraded'
            : 'up',
      x,
      y,
      zone: target.site ? target.site.toLowerCase().replaceAll(' ', '-') : 'core',
    }
    setNodes((current) => [...current, node])
    setSelection({ kind: 'device', id: node.id })
    snapshot()
  }

  function handleCanvasPointerDown(event: React.PointerEvent<SVGSVGElement>) {
    if ((event.target as Element).closest('[data-node]')) return
    panRef.current = { x: event.clientX - pan.x, y: event.clientY - pan.y }
    event.currentTarget.setPointerCapture(event.pointerId)
  }

  function handleCanvasPointerMove(event: React.PointerEvent<SVGSVGElement>) {
    if (dragRef.current) {
      const rect = canvasRef.current?.getBoundingClientRect()
      if (!rect) return
      setNodes((current) =>
        current.map((node) =>
          node.id === dragRef.current?.id
            ? {
                ...node,
                x: (event.clientX - rect.left - pan.x - dragRef.current.dx) / zoom,
                y: (event.clientY - rect.top - pan.y - dragRef.current.dy) / zoom,
              }
            : node,
        ),
      )
      return
    }
    if (panRef.current)
      setPan({ x: event.clientX - panRef.current.x, y: event.clientY - panRef.current.y })
  }

  function handleCanvasPointerUp() {
    dragRef.current = null
    panRef.current = null
  }

  function handleNodePointerDown(event: React.PointerEvent<SVGGElement>, node: CanvasNode) {
    event.stopPropagation()
    const rect = canvasRef.current?.getBoundingClientRect()
    if (!rect) return
    dragRef.current = {
      id: node.id,
      dx: event.clientX - rect.left - pan.x - node.x * zoom,
      dy: event.clientY - rect.top - pan.y - node.y * zoom,
    }
    event.currentTarget.setPointerCapture(event.pointerId)
  }

  function handleNodeClick(event: React.MouseEvent, node: CanvasNode) {
    event.stopPropagation()
    if (connectMode) {
      if (connectSource === null) setConnectSource(node.targetId)
      else if (connectSource !== node.targetId) {
        const link: CanvasLink = {
          id: `local-${nextIdRef.current++}`,
          source: connectSource,
          target: node.targetId,
          kind: 'Ethernet',
          label: 'Ethernet link',
          style: 'solid',
          color: '#64748b',
          speed: '1 Gbps',
          vlan: '',
          status: 'up',
        }
        setLinks((current) => [...current, link])
        setConnectSource(null)
        setConnectMode(false)
        snapshot()
      }
      return
    }
    setSelection({ kind: 'device', id: node.id })
    setSelectedIds((current) =>
      event.shiftKey
        ? current.includes(node.id)
          ? current.filter((id) => id !== node.id)
          : [...current, node.id]
        : [node.id],
    )
  }

  function save() {
    nodes.forEach((node) =>
      nodeMutation.mutate({
        target_id: node.targetId,
        label: node.label,
        layout_x: node.x - 120,
        layout_y: node.y - 80,
      }),
    )
    links
      .filter((link) => link.id.startsWith('local-'))
      .forEach((link) =>
        edgeMutation.mutate({
          source_target_id: link.source,
          target_target_id: link.target,
          kind: link.kind,
        }),
      )
    setSaved(true)
  }

  const selectedNode =
    selection?.kind === 'device' ? nodes.find((node) => node.id === selection.id) : undefined
  const selectedLink =
    selection?.kind === 'link' ? links.find((link) => link.id === selection.id) : undefined

  return (
    <AppLayout>
      <div className="flex h-[calc(100vh-78px)] min-h-[620px] flex-col overflow-hidden rounded-card border border-border bg-surface">
        <div className="flex min-h-14 items-center gap-2 border-b border-border px-3">
          <div className="flex items-center gap-1 text-label text-muted">
            <span>Manage</span>
            <ChevronRight size={14} />
            <span className="font-medium text-ink">Topology</span>
          </div>
          <div className="mx-2 h-5 w-px bg-border" />
          <div className="flex rounded-control border border-control-border p-0.5">
            {(['physical', 'vlan', 'subnet'] as ViewMode[]).map((mode) => (
              <button
                key={mode}
                type="button"
                onClick={() => setViewMode(mode)}
                className={`rounded-[6px] px-2.5 py-1 text-label ${
                  viewMode === mode ? 'bg-primary text-on-primary' : 'text-muted hover:text-ink'
                }`}
              >
                {mode === 'physical'
                  ? 'Physical'
                  : mode === 'vlan'
                    ? 'Layer 2 / VLAN'
                    : 'Layer 3 / Subnet'}
              </button>
            ))}
          </div>
          <div className="ml-auto flex items-center gap-1">
            <IconButton label="Undo" onClick={undo}>
              <Undo2 size={16} />
            </IconButton>
            <IconButton label="Redo" onClick={redo}>
              <Redo2 size={16} />
            </IconButton>
            <button
              type="button"
              className="inline-flex h-8 items-center gap-1 rounded-control border border-control-border px-2 text-label"
            >
              <History size={14} /> Snapshot <ChevronDown size={13} />
            </button>
            <IconButton label="Validate design" onClick={() => setIssuesOpen(true)}>
              <Check size={16} />
            </IconButton>
            <IconButton label="Import">
              <Upload size={16} />
            </IconButton>
            <IconButton label="Export">
              <Download size={16} />
            </IconButton>
            <button
              type="button"
              onClick={save}
              className="inline-flex h-8 items-center gap-1 rounded-control bg-primary px-3 text-label text-on-primary"
            >
              <Save size={15} /> {saved ? 'Saved' : 'Save'}
            </button>
          </div>
        </div>

        <div className="flex min-h-0 flex-1">
          {inventoryOpen ? (
            <aside className="flex w-[292px] shrink-0 flex-col border-r border-border bg-surface">
              <div className="flex h-12 items-center justify-between px-3">
                <div>
                  <h2 className="text-label font-semibold text-ink">Target Devices</h2>
                  <p className="text-[10px] text-muted">
                    {inventory.length} visible · {placedTargetIds.size} placed
                  </p>
                </div>
                <IconButton label="Collapse inventory" onClick={() => setInventoryOpen(false)}>
                  <ChevronLeft size={15} />
                </IconButton>
              </div>
              <div className="border-y border-border p-2">
                <label className="flex h-8 items-center gap-2 rounded-control border border-control-border px-2">
                  <Search size={14} className="text-muted" />
                  <input
                    value={search}
                    onChange={(event) => setSearch(event.target.value)}
                    placeholder="Search targets"
                    className="min-w-0 flex-1 bg-transparent text-label outline-none"
                  />
                </label>
                <div className="mt-2 flex gap-1">
                  <select
                    value={filter}
                    onChange={(event) => setFilter(event.target.value)}
                    className="h-8 min-w-0 flex-1 rounded-control border border-control-border bg-surface px-2 text-label"
                  >
                    <option value="all">All devices</option>
                    <option value="placed">Placed</option>
                    <option value="unplaced">Unplaced</option>
                    <option value="down">Down</option>
                    <option value="degraded">Degraded</option>
                  </select>
                  <IconButton label="Filters">
                    <ListFilter size={15} />
                  </IconButton>
                </div>
              </div>
              <div className="flex-1 overflow-y-auto p-2">
                {inventory.map((target) => {
                  const placed = placedTargetIds.has(target.id)
                  const status = target.state?.health_state ?? 'unknown'
                  return (
                    <div
                      key={target.id}
                      draggable
                      onDragStart={(event) =>
                        event.dataTransfer.setData('target-id', String(target.id))
                      }
                      onClick={() => placeTarget(target)}
                      className={`mb-1 flex cursor-pointer items-center gap-2 rounded-control border p-2 ${
                        placed
                          ? 'border-border bg-background opacity-70'
                          : 'border-control-border bg-surface hover:border-primary'
                      }`}
                    >
                      <div className="flex h-8 w-8 items-center justify-center rounded-control bg-background text-primary">
                        <DeviceIcon kind={inferKind(target)} />
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-label font-medium text-ink">{target.name}</p>
                        <p className="truncate text-[10px] text-muted">
                          {target.host_or_ip} · {target.site ?? 'No site'}
                        </p>
                      </div>
                      {placed ? (
                        <Check size={15} className="text-status-up" />
                      ) : (
                        <Plus size={15} className="text-primary" />
                      )}
                      <span
                        className={`h-2 w-2 rounded-full ${status === 'down' ? 'bg-status-down' : status === 'degraded' ? 'bg-status-warning' : 'bg-status-up'}`}
                      />
                    </div>
                  )
                })}
              </div>
              <Link
                to="/topology/remote-probes"
                className="m-2 inline-flex h-9 items-center justify-center gap-2 rounded-control border border-control-border text-label hover:bg-background"
              >
                <Activity size={15} /> Remote probes
              </Link>
            </aside>
          ) : (
            <button
              type="button"
              onClick={() => setInventoryOpen(true)}
              className="flex w-10 shrink-0 items-center justify-center border-r border-border text-muted"
              aria-label="Open target inventory"
            >
              <ChevronRight size={18} />
            </button>
          )}

          <main
            className="relative min-w-0 flex-1 overflow-hidden bg-[#f6f8fb]"
            onDragOver={(event) => event.preventDefault()}
            onDrop={(event) => {
              event.preventDefault()
              const id = Number(event.dataTransfer.getData('target-id'))
              const target = targetMap.get(id)
              if (target)
                placeTarget(target, (event.clientX - 310) / zoom, (event.clientY - 140) / zoom)
            }}
          >
            <div className="absolute left-3 top-3 z-10 flex gap-1 rounded-control border border-border bg-surface p-1 shadow-sm">
              <IconButton
                label="Zoom out"
                onClick={() => setZoom((value) => Math.max(0.35, value - 0.1))}
              >
                <Minus size={15} />
              </IconButton>
              <span className="flex w-12 items-center justify-center text-label">
                {Math.round(zoom * 100)}%
              </span>
              <IconButton
                label="Zoom in"
                onClick={() => setZoom((value) => Math.min(1.8, value + 0.1))}
              >
                <Plus size={15} />
              </IconButton>
              <IconButton
                label="Fit to screen"
                onClick={() => {
                  setZoom(0.82)
                  setPan({ x: 20, y: 20 })
                }}
              >
                <Maximize2 size={15} />
              </IconButton>
              <IconButton
                label="Auto layout"
                onClick={() =>
                  setNodes((current) =>
                    current.map((node, index) => ({
                      ...node,
                      x: 240 + (index % 4) * 210,
                      y: 180 + Math.floor(index / 4) * 170,
                    })),
                  )
                }
              >
                <Zap size={15} />
              </IconButton>
              <IconButton label="Align horizontally">
                <AlignHorizontalDistributeCenter size={15} />
              </IconButton>
              <IconButton label="Align vertically">
                <AlignVerticalDistributeCenter size={15} />
              </IconButton>
              <IconButton
                label={connectMode ? 'Cancel connect' : 'Click to connect'}
                active={connectMode}
                onClick={() => {
                  setConnectMode((value) => !value)
                  setConnectSource(null)
                }}
              >
                <Link2 size={15} />
              </IconButton>
              <IconButton label="Search canvas">
                <LocateFixed size={15} />
              </IconButton>
            </div>
            <div className="absolute right-3 top-3 z-10 flex gap-1 rounded-control border border-border bg-surface p-1 shadow-sm">
              <label className="flex h-8 items-center gap-1 px-2 text-label">
                <SlidersHorizontal size={14} /> Labels
                <select
                  value={labelDensity}
                  onChange={(event) => setLabelDensity(event.target.value as LabelDensity)}
                  className="bg-transparent text-label"
                >
                  <option value="name">Name</option>
                  <option value="ip">Name + IP</option>
                  <option value="full">Full details</option>
                  <option value="compact">Compact</option>
                </select>
              </label>
              <IconButton label="Layer toggles">
                <Layers3 size={15} />
              </IconButton>
              <IconButton label="Telemetry overlay">
                <Activity size={15} />
              </IconButton>
              <IconButton label="Focus selection">
                <Focus size={15} />
              </IconButton>
            </div>

            <svg
              ref={canvasRef}
              className="h-full w-full cursor-grab active:cursor-grabbing"
              onPointerDown={handleCanvasPointerDown}
              onPointerMove={handleCanvasPointerMove}
              onPointerUp={handleCanvasPointerUp}
              onWheel={(event) => {
                event.preventDefault()
                setZoom((value) => Math.max(0.35, Math.min(1.8, value - event.deltaY * 0.001)))
              }}
              onClick={() => setSelection(null)}
            >
              <defs>
                <pattern id="dot-grid" width="24" height="24" patternUnits="userSpaceOnUse">
                  <circle cx="2" cy="2" r="1" fill="#cbd5e1" />
                </pattern>
                <marker
                  id="arrow"
                  viewBox="0 0 10 10"
                  refX="9"
                  refY="5"
                  markerWidth="6"
                  markerHeight="6"
                  orient="auto-start-reverse"
                >
                  <path d="M 0 0 L 10 5 L 0 10 z" fill="#64748b" />
                </marker>
              </defs>
              <rect width="100%" height="100%" fill="#f6f8fb" />
              <rect width="100%" height="100%" fill="url(#dot-grid)" />
              <g transform={`translate(${pan.x} ${pan.y}) scale(${zoom})`}>
                {viewMode !== 'physical'
                  ? ZONES.map((zone) => (
                      <g key={zone.id}>
                        <rect
                          x={zone.x}
                          y={zone.y}
                          width={zone.w}
                          height={zone.h}
                          rx="18"
                          fill={`${zone.color}08`}
                          stroke={zone.color}
                          strokeOpacity="0.22"
                          strokeDasharray="8 6"
                        />
                        <text
                          x={zone.x + 18}
                          y={zone.y + 28}
                          fill={zone.color}
                          fontSize="13"
                          fontWeight="600"
                        >
                          {zone.label} {viewMode === 'vlan' ? 'VLAN 100' : '10.0.0.0/24'}
                        </text>
                      </g>
                    ))
                  : null}
                {links.map((link) => {
                  const source = nodes.find((node) => node.targetId === link.source)
                  const target = nodes.find((node) => node.targetId === link.target)
                  if (!source || !target) return null
                  const x1 = source.x
                  const y1 = source.y
                  const x2 = target.x
                  const y2 = target.y
                  const mx = (x1 + x2) / 2
                  const my = (y1 + y2) / 2
                  const selected = selection?.kind === 'link' && selection.id === link.id
                  return (
                    <g
                      key={link.id}
                      onClick={(event) => {
                        event.stopPropagation()
                        setSelection({ kind: 'link', id: link.id })
                      }}
                      className="cursor-pointer"
                    >
                      <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="transparent" strokeWidth="14" />
                      <line
                        x1={x1}
                        y1={y1}
                        x2={x2}
                        y2={y2}
                        stroke={selected ? '#4f46e5' : link.color}
                        strokeWidth={selected ? 3 : link.style === 'double' ? 4 : 2}
                        strokeDasharray={
                          link.style === 'dashed'
                            ? '9 7'
                            : link.style === 'dotted'
                              ? '2 7'
                              : undefined
                        }
                        markerEnd="url(#arrow)"
                      />
                      <rect
                        x={mx - 44}
                        y={my - 12}
                        width="88"
                        height="24"
                        rx="12"
                        fill="#ffffff"
                        stroke="#d7dde5"
                      />
                      <text x={mx} y={my + 4} textAnchor="middle" fontSize="10" fill="#475569">
                        {link.speed}
                      </text>
                    </g>
                  )
                })}
                {nodes.map((node) => {
                  const selected =
                    selectedIds.includes(node.id) ||
                    (selection?.kind === 'device' && selection.id === node.id)
                  const active = connectSource === node.targetId
                  return (
                    <g
                      key={node.id}
                      data-node
                      transform={`translate(${node.x - 62} ${node.y - 42})`}
                      onPointerDown={(event) => handleNodePointerDown(event, node)}
                      onClick={(event) => handleNodeClick(event, node)}
                      className="cursor-move"
                    >
                      <rect
                        x="0"
                        y="0"
                        width="124"
                        height="84"
                        rx="12"
                        fill="#ffffff"
                        stroke={selected || active ? '#4f46e5' : '#d7dde5'}
                        strokeWidth={selected || active ? 2 : 1}
                      />
                      <circle cx="19" cy="18" r="4" fill={statusColor(node.status)} />
                      <foreignObject x="14" y="27" width="28" height="28">
                        <div className="flex h-full items-center justify-center text-primary">
                          <DeviceIcon kind={node.kind} size={22} />
                        </div>
                      </foreignObject>
                      <text x="50" y="39" fontSize="11" fontWeight="600" fill="#0f172a">
                        {node.label.slice(0, 15)}
                      </text>
                      {labelDensity !== 'compact' ? (
                        <text x="50" y="56" fontSize="9" fill="#64748b">
                          {labelDensity === 'name' ? node.role : node.ip || node.role}
                        </text>
                      ) : null}
                      {labelDensity === 'full' ? (
                        <text x="50" y="70" fontSize="8" fill="#64748b">
                          {node.role} · {node.site}
                        </text>
                      ) : null}
                      <circle cx="124" cy="42" r="5" fill="#ffffff" stroke="#94a3b8" />
                    </g>
                  )
                })}
              </g>
            </svg>

            <div className="absolute bottom-3 left-3 z-10 rounded-control border border-border bg-surface p-2 shadow-sm">
              <div className="mb-1 flex items-center justify-between text-[10px] text-muted">
                <span>Mini-map</span>
                <Maximize2 size={12} />
              </div>
              <div className="relative h-20 w-36 overflow-hidden rounded bg-[#f1f5f9]">
                {nodes.map((node) => (
                  <span
                    key={node.id}
                    className="absolute h-2 w-3 rounded-sm bg-primary"
                    style={{
                      left: `${Math.min(95, node.x / 15)}%`,
                      top: `${Math.min(90, node.y / 9)}%`,
                    }}
                  />
                ))}
              </div>
            </div>

            {issuesOpen ? (
              <div className="absolute bottom-3 left-52 z-20 w-80 rounded-card border border-border bg-surface p-3 shadow-lg">
                <div className="mb-2 flex items-center justify-between">
                  <h3 className="text-label font-semibold">Design issues · {issues.length}</h3>
                  <IconButton label="Close issues" onClick={() => setIssuesOpen(false)}>
                    <X size={14} />
                  </IconButton>
                </div>
                {issues.length ? (
                  issues.map((issue) => (
                    <button
                      key={issue.id}
                      type="button"
                      onClick={() =>
                        issue.nodeId
                          ? setSelection({ kind: 'device', id: issue.nodeId })
                          : setSelection({ kind: 'link', id: issue.linkId ?? '' })
                      }
                      className="mb-1 flex w-full items-center gap-2 rounded-control px-2 py-1.5 text-left text-label hover:bg-background"
                    >
                      <Zap size={13} className="text-status-warning" /> {issue.label}
                    </button>
                  ))
                ) : (
                  <p className="text-label text-muted">No validation issues found.</p>
                )}
              </div>
            ) : null}
          </main>

          {inspectorOpen ? (
            <aside className="flex w-[330px] shrink-0 flex-col border-l border-border bg-surface">
              <div className="flex h-12 items-center justify-between border-b border-border px-3">
                <h2 className="text-label font-semibold">
                  {selectedNode
                    ? 'Device inspector'
                    : selectedLink
                      ? 'Link inspector'
                      : 'Workspace inspector'}
                </h2>
                <IconButton label="Close inspector" onClick={() => setInspectorOpen(false)}>
                  <PanelRightClose size={15} />
                </IconButton>
              </div>
              <div className="flex-1 overflow-y-auto p-3">
                {selectedNode ? (
                  <>
                    <div className="mb-4 flex items-center gap-3">
                      <div className="flex h-11 w-11 items-center justify-center rounded-control bg-background text-primary">
                        <DeviceIcon kind={selectedNode.kind} size={24} />
                      </div>
                      <div>
                        <h3 className="text-body font-semibold">{selectedNode.label}</h3>
                        <p className="text-label text-muted">
                          {selectedNode.role} · {selectedNode.site}
                        </p>
                      </div>
                    </div>
                    <label className="mb-3 block text-label">
                      Name
                      <input
                        value={selectedNode.label}
                        onChange={(event) =>
                          setNodes((current) =>
                            current.map((node) =>
                              node.id === selectedNode.id
                                ? { ...node, label: event.target.value }
                                : node,
                            ),
                          )
                        }
                        className="mt-1 h-9 w-full rounded-control border border-control-border px-2 text-body"
                      />
                    </label>
                    <label className="mb-3 block text-label">
                      Management IP
                      <input
                        value={selectedNode.ip}
                        onChange={(event) =>
                          setNodes((current) =>
                            current.map((node) =>
                              node.id === selectedNode.id
                                ? { ...node, ip: event.target.value }
                                : node,
                            ),
                          )
                        }
                        className="mt-1 h-9 w-full rounded-control border border-control-border px-2 text-body"
                      />
                    </label>
                    <label className="mb-3 block text-label">
                      Role
                      <input
                        value={selectedNode.role}
                        onChange={(event) =>
                          setNodes((current) =>
                            current.map((node) =>
                              node.id === selectedNode.id
                                ? { ...node, role: event.target.value }
                                : node,
                            ),
                          )
                        }
                        className="mt-1 h-9 w-full rounded-control border border-control-border px-2 text-body"
                      />
                    </label>
                    <label className="mb-3 block text-label">
                      Site / zone
                      <input
                        value={selectedNode.site}
                        onChange={(event) =>
                          setNodes((current) =>
                            current.map((node) =>
                              node.id === selectedNode.id
                                ? { ...node, site: event.target.value }
                                : node,
                            ),
                          )
                        }
                        className="mt-1 h-9 w-full rounded-control border border-control-border px-2 text-body"
                      />
                    </label>
                    <div className="mt-4 rounded-control border border-border p-3">
                      <p className="mb-2 text-label font-semibold">Ports</p>
                      {['Gi0/1', 'Gi0/2', 'Gi0/24', 'SFP1'].map((port) => (
                        <div
                          key={port}
                          className="flex items-center justify-between border-b border-border py-1.5 text-label last:border-0"
                        >
                          <span>{port}</span>
                          <span className="text-muted">
                            {port.startsWith('SFP') ? '10 Gbps' : '1 Gbps'}
                          </span>
                        </div>
                      ))}
                    </div>
                  </>
                ) : selectedLink ? (
                  <>
                    <h3 className="mb-3 text-body font-semibold">{selectedLink.label}</h3>
                    <label className="mb-3 block text-label">
                      Link type
                      <select
                        value={selectedLink.kind}
                        onChange={(event) =>
                          setLinks((current) =>
                            current.map((link) =>
                              link.id === selectedLink.id
                                ? { ...link, kind: event.target.value }
                                : link,
                            ),
                          )
                        }
                        className="mt-1 h-9 w-full rounded-control border border-control-border px-2 text-body"
                      >
                        <option>Ethernet</option>
                        <option>Fiber / SFP</option>
                        <option>Trunk</option>
                        <option>Wireless</option>
                        <option>WAN / MPLS</option>
                        <option>VPN tunnel</option>
                        <option>LAG bundle</option>
                      </select>
                    </label>
                    <label className="mb-3 block text-label">
                      Speed
                      <input
                        value={selectedLink.speed}
                        onChange={(event) =>
                          setLinks((current) =>
                            current.map((link) =>
                              link.id === selectedLink.id
                                ? { ...link, speed: event.target.value }
                                : link,
                            ),
                          )
                        }
                        className="mt-1 h-9 w-full rounded-control border border-control-border px-2 text-body"
                      />
                    </label>
                    <label className="mb-3 block text-label">
                      VLAN
                      <input
                        value={selectedLink.vlan}
                        onChange={(event) =>
                          setLinks((current) =>
                            current.map((link) =>
                              link.id === selectedLink.id
                                ? { ...link, vlan: event.target.value }
                                : link,
                            ),
                          )
                        }
                        className="mt-1 h-9 w-full rounded-control border border-control-border px-2 text-body"
                      />
                    </label>
                    <label className="mb-3 block text-label">
                      Note
                      <textarea
                        value={selectedLink.label}
                        onChange={(event) =>
                          setLinks((current) =>
                            current.map((link) =>
                              link.id === selectedLink.id
                                ? { ...link, label: event.target.value }
                                : link,
                            ),
                          )
                        }
                        className="mt-1 min-h-20 w-full rounded-control border border-control-border p-2 text-body"
                      />
                    </label>
                  </>
                ) : (
                  <div className="rounded-control border border-dashed border-control-border p-5 text-center">
                    <AppWindow size={28} className="mx-auto mb-2 text-muted" />
                    <h3 className="text-label font-semibold">Select a device or link</h3>
                    <p className="mt-1 text-label text-muted">
                      The contextual inspector shows properties, ports, link style, VLAN, speed and
                      notes.
                    </p>
                  </div>
                )}
              </div>
            </aside>
          ) : (
            <button
              type="button"
              onClick={() => setInspectorOpen(true)}
              className="flex w-10 shrink-0 items-center justify-center border-l border-border text-muted"
              aria-label="Open inspector"
            >
              <ChevronLeft size={18} />
            </button>
          )}
        </div>
      </div>
    </AppLayout>
  )
}
