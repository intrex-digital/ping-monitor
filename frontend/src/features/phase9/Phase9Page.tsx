import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { AppLayout } from '@/app/AppLayout'
import { Button, Card, QueryErrors } from '@/components'
import { useTargets } from '@/features/targets/useTargets'
import {
  enrollRemoteProbe,
  fetchAffectedSubtree,
  fetchRemoteProbes,
  fetchTopology,
  revokeRemoteProbe,
  saveTopologyEdge,
  saveTopologyNode,
  deleteTopologyEdge,
} from '@/services/phase9'

const INPUT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body'

export function Phase9Page() {
  const queryClient = useQueryClient()
  const targets = useTargets()
  const probes = useQuery({
    queryKey: ['remote-probes'],
    queryFn: fetchRemoteProbes,
  })
  const topology = useQuery({
    queryKey: ['topology'],
    queryFn: fetchTopology,
  })
  const [probeName, setProbeName] = useState('')
  const [region, setRegion] = useState('')
  const [sourceIp, setSourceIp] = useState('')
  const [staleSeconds, setStaleSeconds] = useState('300')
  const [assignedIds, setAssignedIds] = useState<number[]>([])
  const [enrollmentToken, setEnrollmentToken] = useState('')
  const [sourceTarget, setSourceTarget] = useState('')
  const [targetTarget, setTargetTarget] = useState('')
  const [selectedAffected, setSelectedAffected] = useState<number | null>(null)
  const [affected, setAffected] = useState<number[]>([])
  const [error, setError] = useState<string | null>(null)

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ['remote-probes'] })
    void queryClient.invalidateQueries({ queryKey: ['topology'] })
  }
  const enrollMutation = useMutation({
    mutationFn: enrollRemoteProbe,
    onSuccess: (enrollment) => {
      setEnrollmentToken(enrollment.enrollment_token)
      setAssignedIds([])
      setError(null)
      invalidate()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const revokeMutation = useMutation({
    mutationFn: revokeRemoteProbe,
    onSuccess: invalidate,
    onError: (cause: Error) => setError(cause.message),
  })
  const edgeMutation = useMutation({
    mutationFn: saveTopologyEdge,
    onSuccess: invalidate,
    onError: (cause: Error) => setError(cause.message),
  })
  const nodeMutation = useMutation({
    mutationFn: saveTopologyNode,
    onSuccess: invalidate,
    onError: (cause: Error) => setError(cause.message),
  })
  const deleteEdgeMutation = useMutation({
    mutationFn: deleteTopologyEdge,
    onSuccess: invalidate,
    onError: (cause: Error) => setError(cause.message),
  })

  const targetNames = useMemo(
    () => new Map((targets.data ?? []).map((target) => [target.id, target.name])),
    [targets.data],
  )

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-section-title">Remote probes and topology</h1>
          <p className="text-label text-muted">
            Enroll isolated probe workers, assign targets and map dependency impact.
          </p>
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
              resource: 'remote probes',
              isError: probes.isError,
              error: probes.error,
              onRetry: () => void probes.refetch(),
            },
            {
              resource: 'topology',
              isError: topology.isError,
              error: topology.error,
              onRetry: () => void topology.refetch(),
            },
          ]}
        />
        {error ? (
          <p role="alert" className="text-body text-status-down">
            {error}
          </p>
        ) : null}

        <div className="grid gap-3 lg:grid-cols-2">
          <Card>
            <h2 className="mb-2 text-subsection-title">Remote probes</h2>
            <div className="grid gap-2 sm:grid-cols-2">
              <input
                className={INPUT}
                value={probeName}
                onChange={(event) => setProbeName(event.target.value)}
                placeholder="Probe name"
                aria-label="Remote probe name"
              />
              <input
                className={INPUT}
                value={region}
                onChange={(event) => setRegion(event.target.value)}
                placeholder="Region or site"
                aria-label="Remote probe region"
              />
              <input
                className={INPUT}
                value={sourceIp}
                onChange={(event) => setSourceIp(event.target.value)}
                placeholder="Exact source IP policy"
                aria-label="Remote probe source IP"
              />
              <input
                className={INPUT}
                type="number"
                min="60"
                max="86400"
                value={staleSeconds}
                onChange={(event) => setStaleSeconds(event.target.value)}
                aria-label="Stale timeout"
              />
              <fieldset className="sm:col-span-2">
                <legend className="mb-1 text-label font-medium">Assigned targets</legend>
                <div className="max-h-32 overflow-y-auto rounded-control border border-control-border p-2">
                  {(targets.data ?? []).map((target) => (
                    <label
                      key={target.id}
                      className="mr-3 inline-flex items-center gap-1 text-label"
                    >
                      <input
                        type="checkbox"
                        checked={assignedIds.includes(target.id)}
                        onChange={(event) =>
                          setAssignedIds((current) =>
                            event.target.checked
                              ? [...current, target.id]
                              : current.filter((id) => id !== target.id),
                          )
                        }
                      />
                      {target.name}
                    </label>
                  ))}
                </div>
              </fieldset>
              <Button
                onClick={() =>
                  enrollMutation.mutate({
                    name: probeName,
                    region_or_site: region || null,
                    stale_after_seconds: Number(staleSeconds),
                    target_ids: assignedIds,
                    source_ip: sourceIp || null,
                  })
                }
                disabled={!probeName || enrollMutation.isPending}
              >
                Enroll probe
              </Button>
            </div>
            {enrollmentToken ? (
              <p className="mt-3 break-all rounded-control border border-border p-2 font-mono text-label">
                Enrollment token: {enrollmentToken}
              </p>
            ) : null}
            <ul className="mt-3 divide-y divide-border">
              {(probes.data ?? []).map((probe) => (
                <li
                  key={probe.id}
                  className="flex flex-wrap items-center justify-between gap-2 py-2 text-body"
                >
                  <span>
                    {probe.name} · {probe.region_or_site ?? 'no region'} ·{' '}
                    {probe.stale ? 'offline/stale' : probe.status}
                    <span className="ml-2 text-label text-muted">
                      {probe.assigned_target_ids.length} targets
                    </span>
                  </span>
                  {probe.status !== 'draining' ? (
                    <Button variant="secondary" onClick={() => revokeMutation.mutate(probe.id)}>
                      Revoke
                    </Button>
                  ) : null}
                </li>
              ))}
            </ul>
          </Card>

          <Card>
            <h2 className="mb-2 text-subsection-title">Topology edges</h2>
            <div className="grid gap-2 sm:grid-cols-2">
              <select
                className={INPUT}
                value={sourceTarget}
                onChange={(event) => setSourceTarget(event.target.value)}
                aria-label="Topology source target"
              >
                <option value="">Source target</option>
                {(targets.data ?? []).map((target) => (
                  <option key={target.id} value={target.id}>
                    {target.name}
                  </option>
                ))}
              </select>
              <select
                className={INPUT}
                value={targetTarget}
                onChange={(event) => setTargetTarget(event.target.value)}
                aria-label="Topology destination target"
              >
                <option value="">Target</option>
                {(targets.data ?? []).map((target) => (
                  <option key={target.id} value={target.id}>
                    {target.name}
                  </option>
                ))}
              </select>
              <Button
                onClick={() =>
                  edgeMutation.mutate({
                    source_target_id: Number(sourceTarget),
                    target_target_id: Number(targetTarget),
                    kind: 'dependency',
                  })
                }
                disabled={!sourceTarget || !targetTarget}
              >
                Add dependency
              </Button>
            </div>
            <div className="mt-3 grid gap-2 sm:grid-cols-2">
              <select
                className={INPUT}
                value={selectedAffected ?? ''}
                onChange={(event) =>
                  setSelectedAffected(event.target.value ? Number(event.target.value) : null)
                }
                aria-label="Affected-subtree root"
              >
                <option value="">Show affected subtree</option>
                {(targets.data ?? []).map((target) => (
                  <option key={target.id} value={target.id}>
                    {target.name}
                  </option>
                ))}
              </select>
              <Button
                variant="secondary"
                disabled={selectedAffected === null}
                onClick={() => {
                  if (selectedAffected !== null) {
                    void fetchAffectedSubtree(selectedAffected)
                      .then(setAffected)
                      .catch((cause: Error) => setError(cause.message))
                  }
                }}
              >
                Calculate
              </Button>
            </div>
            {affected.length > 0 ? (
              <p className="mt-2 text-label text-muted">
                Affected: {affected.map((id) => targetNames.get(id) ?? `Target ${id}`).join(', ')}
              </p>
            ) : null}
            <ul className="mt-3 max-h-56 divide-y divide-border overflow-y-auto">
              {(topology.data?.edges ?? []).map((edge) => (
                <li
                  key={edge.id}
                  className="flex items-center justify-between gap-2 py-2 text-body"
                >
                  <span>
                    {targetNames.get(edge.source_target_id) ?? `Target ${edge.source_target_id}`} →{' '}
                    {targetNames.get(edge.target_target_id) ?? `Target ${edge.target_target_id}`}
                  </span>
                  <Button variant="secondary" onClick={() => deleteEdgeMutation.mutate(edge.id)}>
                    Remove
                  </Button>
                </li>
              ))}
            </ul>
          </Card>
        </div>

        <Card>
          <h2 className="mb-2 text-subsection-title">Live topology</h2>
          <div className="relative h-[420px] overflow-auto rounded-control border border-control-border bg-background">
            <div className="relative min-h-[420px] min-w-[960px]">
              {(topology.data?.nodes ?? []).map((node) => (
                <button
                  key={node.id}
                  type="button"
                  draggable
                  className={`absolute inline-flex h-12 w-36 items-center justify-center rounded-control border px-2 text-label ${
                    node.health_state === 'down'
                      ? 'border-status-down bg-status-down-bg text-status-down'
                      : node.health_state === 'degraded'
                        ? 'border-status-warning bg-status-warning-bg text-status-warning'
                        : 'border-border bg-surface text-ink'
                  }`}
                  style={{
                    left: `${80 + node.layout_x}px`,
                    top: `${40 + node.layout_y}px`,
                  }}
                  onClick={() => {
                    nodeMutation.mutate({
                      target_id: node.target_id,
                      label: node.label,
                      layout_x: node.layout_x,
                      layout_y: node.layout_y,
                    })
                  }}
                  onDragEnd={(event) => {
                    const parent = event.currentTarget.parentElement
                    if (!parent) return
                    const rect = parent.getBoundingClientRect()
                    nodeMutation.mutate({
                      target_id: node.target_id,
                      label: node.label,
                      layout_x: Math.max(-80, event.clientX - rect.left - 80),
                      layout_y: Math.max(-40, event.clientY - rect.top - 40),
                    })
                  }}
                  title={`${node.label}: ${node.health_state}`}
                >
                  {node.label}
                </button>
              ))}
            </div>
          </div>
        </Card>
      </div>
    </AppLayout>
  )
}
