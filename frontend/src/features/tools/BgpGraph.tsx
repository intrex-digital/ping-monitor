import { useMemo, useState } from 'react'
import { ExternalLink, Minus, Plus, RotateCcw } from 'lucide-react'

import { Badge, Button } from '@/components'
import type { BgpGraphData, BgpGraphNode, BgpNodeRole } from '@/types/tools'

type RoleFilter = 'all' | 'upstream' | 'peer' | 'downstream'

interface PositionedNode extends BgpGraphNode {
  readonly x: number
  readonly y: number
  readonly width: number
  readonly height: number
}

const ROLE_STYLES: Record<
  BgpNodeRole,
  {
    readonly fill: string
    readonly stroke: string
    readonly text: string
    readonly edge: string
    readonly label: string
    readonly tone: 'up' | 'down' | 'warning' | 'neutral'
  }
> = {
  target: {
    fill: 'var(--color-primary)',
    stroke: 'var(--color-primary)',
    text: '#ffffff',
    edge: 'var(--color-primary)',
    label: 'Target ASN',
    tone: 'neutral',
  },
  upstream: {
    fill: 'var(--color-surface)',
    stroke: '#2563eb',
    text: 'var(--color-ink)',
    edge: '#2563eb',
    label: 'Upstream',
    tone: 'warning',
  },
  peer: {
    fill: 'var(--color-surface)',
    stroke: '#7c3aed',
    text: 'var(--color-ink)',
    edge: '#7c3aed',
    label: 'Peer',
    tone: 'neutral',
  },
  downstream: {
    fill: 'var(--color-surface)',
    stroke: '#059669',
    text: 'var(--color-ink)',
    edge: '#059669',
    label: 'Downstream',
    tone: 'up',
  },
}

function truncateLabel(value: string, maxLen = 14): string {
  return value.length > maxLen ? `${value.slice(0, maxLen - 1)}…` : value
}

function layoutGraph(
  graph: BgpGraphData,
  roleFilter: RoleFilter,
): {
  nodes: PositionedNode[]
  nodeById: Map<string, PositionedNode>
  width: number
  height: number
} {
  const targetNode =
    graph.nodes.find((node) => node.role === 'target') ??
    ({
      id: graph.root_asn,
      asn: graph.root_asn,
      label: graph.root_label,
      role: 'target',
      peers: graph.summary.total,
    } satisfies BgpGraphNode)

  const upstreams =
    roleFilter === 'all' || roleFilter === 'upstream'
      ? graph.nodes.filter((node) => node.role === 'upstream')
      : []
  const downstreams =
    roleFilter === 'all' || roleFilter === 'downstream'
      ? graph.nodes.filter((node) => node.role === 'downstream')
      : []
  const peers =
    roleFilter === 'all' || roleFilter === 'peer'
      ? graph.nodes.filter((node) => node.role === 'peer')
      : []

  const topPeers = peers.filter((_, index) => index % 2 === 0)
  const bottomPeers = peers.filter((_, index) => index % 2 === 1)

  const sideNodeW = 128
  const sideNodeH = 38
  const sideGapY = 12
  const peerNodeW = 116
  const peerNodeH = 36
  const peerGapX = 12
  const centerNodeW = 176
  const centerNodeH = 60

  const leftColHeight = upstreams.length * (sideNodeH + sideGapY)
  const rightColHeight = downstreams.length * (sideNodeH + sideGapY)
  const middleBandHeight = Math.max(220, leftColHeight, rightColHeight)

  const topBandHeight = topPeers.length > 0 ? 112 : 36
  const bottomBandHeight = bottomPeers.length > 0 ? 112 : 36
  const height = topBandHeight + middleBandHeight + bottomBandHeight

  const maxPeerRowWidth =
    Math.max(topPeers.length, bottomPeers.length) * (peerNodeW + peerGapX) + 80
  const minCenterWidth = Math.max(360, maxPeerRowWidth)
  const leftMargin = upstreams.length > 0 ? 220 : 80
  const rightMargin = downstreams.length > 0 ? 220 : 80
  const width = Math.max(880, leftMargin + minCenterWidth + rightMargin)

  const centerX = width / 2
  const centerY = topBandHeight + middleBandHeight / 2

  const positioned: PositionedNode[] = [
    {
      ...targetNode,
      x: centerX,
      y: centerY,
      width: centerNodeW,
      height: centerNodeH,
    },
  ]

  // Place upstreams on the left column
  if (upstreams.length > 0) {
    const startY =
      centerY - ((upstreams.length - 1) * (sideNodeH + sideGapY)) / 2
    const colX = 94
    upstreams.forEach((node, index) => {
      positioned.push({
        ...node,
        x: colX,
        y: startY + index * (sideNodeH + sideGapY),
        width: sideNodeW,
        height: sideNodeH,
      })
    })
  }

  // Place downstreams on the right column
  if (downstreams.length > 0) {
    const startY =
      centerY - ((downstreams.length - 1) * (sideNodeH + sideGapY)) / 2
    const colX = width - 94
    downstreams.forEach((node, index) => {
      positioned.push({
        ...node,
        x: colX,
        y: startY + index * (sideNodeH + sideGapY),
        width: sideNodeW,
        height: sideNodeH,
      })
    })
  }

  // Place peers horizontally above and below the center hub
  const placePeerRow = (row: readonly BgpGraphNode[], y: number) => {
    if (row.length === 0) return
    const totalRowW = row.length * peerNodeW + (row.length - 1) * peerGapX
    const startX = centerX - totalRowW / 2 + peerNodeW / 2
    row.forEach((node, index) => {
      positioned.push({
        ...node,
        x: startX + index * (peerNodeW + peerGapX),
        y,
        width: peerNodeW,
        height: peerNodeH,
      })
    })
  }

  placePeerRow(topPeers, 46)
  placePeerRow(bottomPeers, height - 46)

  const nodeById = new Map<string, PositionedNode>()
  for (const node of positioned) {
    nodeById.set(node.id, node)
  }

  return { nodes: positioned, nodeById, width, height }
}

function edgePath(from: PositionedNode, to: PositionedNode, role: BgpNodeRole): string {
  if (role === 'upstream') {
    const x1 = from.x + from.width / 2
    const y1 = from.y
    const x2 = to.x - to.width / 2
    const y2 = to.y
    const cx = (x1 + x2) / 2
    return `M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}`
  }
  if (role === 'downstream') {
    const x1 = from.x + from.width / 2
    const y1 = from.y
    const x2 = to.x - to.width / 2
    const y2 = to.y
    const cx = (x1 + x2) / 2
    return `M ${x1} ${y1} C ${cx} ${y1}, ${cx} ${y2}, ${x2} ${y2}`
  }
  const isAbove = from.y < to.y
  const x1 = from.x
  const y1 = isAbove ? from.y + from.height / 2 : from.y - from.height / 2
  const x2 = to.x
  const y2 = isAbove ? to.y - to.height / 2 : to.y + to.height / 2
  const cy = (y1 + y2) / 2
  return `M ${x1} ${y1} C ${x1} ${cy}, ${x2} ${cy}, ${x2} ${y2}`
}

export function BgpGraph({
  graph,
  heNetUrl,
  onSelectAsn,
}: {
  graph: BgpGraphData
  heNetUrl?: string | null
  onSelectAsn?: (asn: string) => void
}) {
  const [roleFilter, setRoleFilter] = useState<RoleFilter>('all')
  const [selectedId, setSelectedId] = useState<string>(graph.root_asn)
  const [hoveredId, setHoveredId] = useState<string | null>(null)
  const [zoom, setZoom] = useState(1)

  const layout = useMemo(() => layoutGraph(graph, roleFilter), [graph, roleFilter])
  const selectedNode = layout.nodeById.get(selectedId) ?? layout.nodeById.get(graph.root_asn) ?? null
  const hoveredNode = hoveredId ? (layout.nodeById.get(hoveredId) ?? null) : null
  const activeHighlightNode = hoveredNode ?? selectedNode

  const visibleEdges = useMemo(
    () =>
      graph.edges.filter((edge) => {
        if (roleFilter !== 'all' && edge.role !== roleFilter) return false
        return layout.nodeById.has(edge.from) && layout.nodeById.has(edge.to)
      }),
    [graph.edges, layout.nodeById, roleFilter],
  )

  const validHeUrl =
    typeof heNetUrl === 'string' && heNetUrl.startsWith('https://bgp.he.net/') ? heNetUrl : null

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Graph role filter">
          {(
            [
              { id: 'all', label: `All (${String(graph.summary.total)})` },
              { id: 'upstream', label: `Upstreams (${String(graph.summary.upstreams)})` },
              { id: 'peer', label: `Peers (${String(graph.summary.peers)})` },
              { id: 'downstream', label: `Downstreams (${String(graph.summary.downstreams)})` },
            ] as const
          ).map((item) => (
            <Button
              key={item.id}
              type="button"
              size="touch"
              variant={roleFilter === item.id ? 'primary' : 'secondary'}
              aria-pressed={roleFilter === item.id}
              onClick={() => setRoleFilter(item.id)}
            >
              {item.label}
            </Button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <div className="inline-flex items-center rounded-control border border-border bg-surface">
            <button
              type="button"
              aria-label="Zoom out graph"
              className="inline-flex h-8 w-8 items-center justify-center text-ink hover:bg-background"
              onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.15).toFixed(2))))}
            >
              <Minus aria-hidden="true" className="size-3.5" />
            </button>
            <span className="min-w-12 text-center font-mono text-label text-muted">
              {Math.round(zoom * 100)}%
            </span>
            <button
              type="button"
              aria-label="Zoom in graph"
              className="inline-flex h-8 w-8 items-center justify-center text-ink hover:bg-background"
              onClick={() => setZoom((z) => Math.min(2, Number((z + 0.15).toFixed(2))))}
            >
              <Plus aria-hidden="true" className="size-3.5" />
            </button>
            <button
              type="button"
              aria-label="Reset graph zoom"
              className="inline-flex h-8 w-8 items-center justify-center border-l border-border text-ink hover:bg-background"
              onClick={() => setZoom(1)}
            >
              <RotateCcw aria-hidden="true" className="size-3.5" />
            </button>
          </div>
          {validHeUrl ? (
            <a
              href={validHeUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex h-8 items-center gap-1.5 rounded-control border border-border bg-surface px-2.5 text-label text-primary hover:bg-background"
            >
              bgp.he.net
              <ExternalLink aria-hidden="true" className="size-3.5" />
            </a>
          ) : null}
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-4 text-label text-muted">
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block size-2.5 rounded-full bg-[#2563eb]" />
          Upstream (left → target)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block size-2.5 rounded-full bg-[#7c3aed]" />
          Peer (above/below)
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="inline-block size-2.5 rounded-full bg-[#059669]" />
          Downstream (target → right)
        </span>
        {graph.summary.truncated ? (
          <Badge tone="warning">Showing top neighbours per role</Badge>
        ) : null}
      </div>

      <div className="overflow-auto rounded-control border border-border bg-background/40 p-2">
        <div
          className="relative"
          style={{
            width: `${String(Math.round(layout.width * zoom))}px`,
            height: `${String(Math.round(layout.height * zoom))}px`,
            minWidth: '100%',
          }}
        >
          <svg
            role="img"
            aria-label={`BGP propagation graph for ${graph.root_asn} (${graph.af})`}
            width={Math.round(layout.width * zoom)}
            height={Math.round(layout.height * zoom)}
            viewBox={`0 0 ${String(layout.width)} ${String(layout.height)}`}
            className="block min-w-full"
          >
            <defs>
              <marker
                id="bgp-arrow-upstream"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 0 L 10 5 L 0 10 z" fill="#2563eb" />
              </marker>
              <marker
                id="bgp-arrow-downstream"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 0 L 10 5 L 0 10 z" fill="#059669" />
              </marker>
            </defs>

            <g>
              {visibleEdges.map((edge, idx) => {
                const from = layout.nodeById.get(edge.from)
                const to = layout.nodeById.get(edge.to)
                if (!from || !to) return null
                const style = ROLE_STYLES[edge.role]
                const isHighlighted =
                  activeHighlightNode !== null &&
                  (activeHighlightNode.role === 'target' ||
                    edge.from === activeHighlightNode.id ||
                    edge.to === activeHighlightNode.id)
                const strokeWidth = Math.min(3.5, Math.max(1.2, ((edge.peers ?? 1) / 100) * 1.8 + 1.2))
                return (
                  <path
                    key={`${edge.from}-${edge.to}-${String(idx)}`}
                    d={edgePath(from, to, edge.role)}
                    fill="none"
                    stroke={style.edge}
                    strokeWidth={strokeWidth}
                    strokeDasharray={edge.role === 'peer' ? '5 4' : undefined}
                    opacity={isHighlighted ? 0.78 : 0.2}
                    markerEnd={
                      edge.role === 'upstream'
                        ? 'url(#bgp-arrow-upstream)'
                        : edge.role === 'downstream'
                          ? 'url(#bgp-arrow-downstream)'
                          : undefined
                    }
                  />
                )
              })}
            </g>

            <g>
              {layout.nodes.map((node) => {
                const style = ROLE_STYLES[node.role]
                const selected = selectedId === node.id
                const hovered = hoveredId === node.id
                const rx = node.role === 'target' ? 12 : 8
                const descText =
                  node.description ?? (node.label && node.label !== node.asn ? node.label : null)
                return (
                  <g
                    key={node.id}
                    transform={`translate(${String(node.x)}, ${String(node.y)})`}
                    className="cursor-pointer outline-none"
                    tabIndex={0}
                    role="button"
                    aria-label={descText ? `${node.asn} — ${descText}` : node.asn}
                    onClick={() => setSelectedId(node.id)}
                    onMouseEnter={() => setHoveredId(node.id)}
                    onMouseLeave={() => setHoveredId((prev) => (prev === node.id ? null : prev))}
                    onFocus={() => setHoveredId(node.id)}
                    onBlur={() => setHoveredId((prev) => (prev === node.id ? null : prev))}
                  >
                    <rect
                      x={-node.width / 2}
                      y={-node.height / 2}
                      width={node.width}
                      height={node.height}
                      rx={rx}
                      fill={style.fill}
                      stroke={selected || hovered ? '#f59e0b' : style.stroke}
                      strokeWidth={selected || hovered ? 3 : node.role === 'target' ? 2.5 : 1.5}
                    />
                    <text
                      textAnchor="middle"
                      y={node.role === 'target' ? -6 : descText ? -3 : 4}
                      fontSize={node.role === 'target' ? 14 : 11}
                      fontWeight={700}
                      fontFamily="var(--font-mono, monospace)"
                      fill={style.text}
                    >
                      {node.asn}
                    </text>
                    {node.role === 'target' ? (
                      <text
                        textAnchor="middle"
                        y={14}
                        fontSize={11}
                        fill="rgba(255,255,255,0.9)"
                      >
                        {truncateLabel(descText || graph.af, 20)}
                      </text>
                    ) : descText ? (
                      <text
                        textAnchor="middle"
                        y={11}
                        fontSize={9.5}
                        fill="var(--color-muted)"
                      >
                        {truncateLabel(descText, 16)}
                      </text>
                    ) : (
                      <text
                        textAnchor="middle"
                        y={11}
                        fontSize={9.5}
                        fill="var(--color-muted)"
                      >
                        {node.peers !== undefined ? `${String(node.peers)} peers` : node.role}
                      </text>
                    )}
                  </g>
                )
              })}
            </g>
          </svg>

          {hoveredNode ? (
            (() => {
              const svgW = Math.round(layout.width * zoom)
              const svgH = Math.round(layout.height * zoom)
              const estW = 248
              const estH = 88
              const pad = 8
              const nodeLeft = (hoveredNode.x - hoveredNode.width / 2) * zoom
              const nodeRight = (hoveredNode.x + hoveredNode.width / 2) * zoom
              const nodeTop = (hoveredNode.y - hoveredNode.height / 2) * zoom
              const nodeBottom = (hoveredNode.y + hoveredNode.height / 2) * zoom
              const nodeCenterX = hoveredNode.x * zoom
              const nodeCenterY = hoveredNode.y * zoom

              let leftPx: number
              let topPx: number

              if (hoveredNode.role === 'upstream') {
                leftPx = nodeRight + 10
                topPx = nodeCenterY - estH / 2
              } else if (hoveredNode.role === 'downstream') {
                leftPx = nodeLeft - estW - 10
                topPx = nodeCenterY - estH / 2
              } else if (hoveredNode.role === 'peer') {
                leftPx = nodeCenterX - estW / 2
                topPx = hoveredNode.y < layout.height / 2 ? nodeBottom + 8 : nodeTop - estH - 8
              } else {
                leftPx = nodeCenterX - estW / 2
                topPx = nodeTop - estH - 8
                if (topPx < pad) topPx = nodeBottom + 8
              }

              leftPx = Math.max(pad, Math.min(svgW - estW - pad, Math.round(leftPx)))
              topPx = Math.max(pad, Math.min(svgH - estH - pad, Math.round(topPx)))

              const tooltipDesc =
                hoveredNode.description ??
                (hoveredNode.label && hoveredNode.label !== hoveredNode.asn
                  ? hoveredNode.label
                  : 'No description available')

              return (
                <div
                  role="tooltip"
                  className="pointer-events-none absolute z-10 w-[248px] rounded-control border border-border bg-surface px-2.5 py-1.5 text-label shadow-md"
                  style={{ left: `${String(leftPx)}px`, top: `${String(topPx)}px` }}
                >
                  <div className="flex items-center gap-1.5 font-mono font-semibold text-ink">
                    <span>{hoveredNode.asn}</span>
                    <Badge tone={ROLE_STYLES[hoveredNode.role].tone}>
                      {ROLE_STYLES[hoveredNode.role].label}
                    </Badge>
                  </div>
                  <p className="mt-0.5 break-words text-ink">{tooltipDesc}</p>
                  {hoveredNode.peers !== undefined ? (
                    <p className="text-[11px] text-muted">{hoveredNode.peers} peers</p>
                  ) : null}
                </div>
              )
            })()
          ) : null}
        </div>
      </div>

      {selectedNode ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-control border border-border bg-surface px-3 py-2 text-label">
          <div className="flex flex-wrap items-center gap-2.5">
            <span className="font-mono text-body font-semibold text-ink">{selectedNode.asn}</span>
            <Badge tone={ROLE_STYLES[selectedNode.role].tone}>
              {ROLE_STYLES[selectedNode.role].label}
            </Badge>
            {selectedNode.label && selectedNode.label !== selectedNode.asn ? (
              <span className="text-muted">{selectedNode.label}</span>
            ) : null}
            {selectedNode.power ? (
              <span className="text-muted">power: {selectedNode.power}</span>
            ) : null}
            {selectedNode.v4_peers !== undefined || selectedNode.v6_peers !== undefined ? (
              <span className="text-muted">
                v4: {selectedNode.v4_peers ?? 0} / v6: {selectedNode.v6_peers ?? 0}
              </span>
            ) : null}
          </div>
          {onSelectAsn && selectedNode.role !== 'target' ? (
            <Button
              type="button"
              size="touch"
              variant="secondary"
              onClick={() => onSelectAsn(selectedNode.asn)}
            >
              Graph {selectedNode.asn}
            </Button>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}
