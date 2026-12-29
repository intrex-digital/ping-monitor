import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { AppLayout } from '@/app/AppLayout'
import { Button, Card, QueryErrors } from '@/components'
import { useTargets } from '@/features/targets/useTargets'
import {
  createPatternRule,
  deletePatternRule,
  deleteSnmpProfile,
  fetchPatternRules,
  fetchSnmpProfiles,
  fetchSnmpSamples,
  fetchSyslog,
  fetchTraps,
  saveSnmpProfile,
} from '@/services/observability'

const INPUT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body'

export function ObservabilityPage() {
  const queryClient = useQueryClient()
  const targets = useTargets()
  const profiles = useQuery({
    queryKey: ['snmp-profiles'],
    queryFn: fetchSnmpProfiles,
  })
  const traps = useQuery({ queryKey: ['snmp-traps'], queryFn: fetchTraps })
  const syslog = useQuery({ queryKey: ['syslog-events'], queryFn: () => fetchSyslog({}) })
  const patterns = useQuery({
    queryKey: ['observability-patterns'],
    queryFn: fetchPatternRules,
  })
  const [targetId, setTargetId] = useState('')
  const [version, setVersion] = useState<'v2c' | 'v3'>('v2c')
  const [community, setCommunity] = useState('')
  const [username, setUsername] = useState('')
  const [authKey, setAuthKey] = useState('')
  const [privacyKey, setPrivacyKey] = useState('')
  const [ruleName, setRuleName] = useState('')
  const [ruleSource, setRuleSource] = useState<'trap' | 'syslog'>('syslog')
  const [rulePattern, setRulePattern] = useState('')
  const [ruleSeverity, setRuleSeverity] = useState<'warning' | 'critical'>('warning')
  const [error, setError] = useState<string | null>(null)
  const [selectedTarget, setSelectedTarget] = useState<number | null>(null)

  const samples = useQuery({
    queryKey: ['snmp-samples', selectedTarget],
    queryFn: () => fetchSnmpSamples(selectedTarget ?? 0),
    enabled: selectedTarget !== null,
  })

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ['snmp-profiles'] })
    void queryClient.invalidateQueries({ queryKey: ['snmp-traps'] })
    void queryClient.invalidateQueries({ queryKey: ['syslog-events'] })
    void queryClient.invalidateQueries({ queryKey: ['observability-patterns'] })
  }
  const profileMutation = useMutation({
    mutationFn: saveSnmpProfile,
    onSuccess: () => {
      setError(null)
      setCommunity('')
      setAuthKey('')
      setPrivacyKey('')
      invalidate()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const deleteProfileMutation = useMutation({
    mutationFn: deleteSnmpProfile,
    onSuccess: invalidate,
    onError: (cause: Error) => setError(cause.message),
  })
  const ruleMutation = useMutation({
    mutationFn: createPatternRule,
    onSuccess: () => {
      setRuleName('')
      setRulePattern('')
      invalidate()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const deleteRuleMutation = useMutation({
    mutationFn: deletePatternRule,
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
          <h1 className="text-section-title">SNMP and observability</h1>
          <p className="text-label text-muted">
            Encrypted SNMP profiles, bounded trap/syslog evidence and pattern incidents.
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
              resource: 'SNMP profiles',
              isError: profiles.isError,
              error: profiles.error,
              onRetry: () => void profiles.refetch(),
            },
            {
              resource: 'SNMP traps',
              isError: traps.isError,
              error: traps.error,
              onRetry: () => void traps.refetch(),
            },
            {
              resource: 'syslog events',
              isError: syslog.isError,
              error: syslog.error,
              onRetry: () => void syslog.refetch(),
            },
            {
              resource: 'pattern rules',
              isError: patterns.isError,
              error: patterns.error,
              onRetry: () => void patterns.refetch(),
            },
            {
              resource: 'SNMP samples',
              isError: samples.isError,
              error: samples.error,
              onRetry: () => void samples.refetch(),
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
            <h2 className="mb-2 text-subsection-title">SNMP polling profiles</h2>
            <div className="grid gap-2 sm:grid-cols-2">
              <select
                className={INPUT}
                value={targetId}
                onChange={(event) => setTargetId(event.target.value)}
                aria-label="SNMP target"
              >
                <option value="">Choose target</option>
                {(targets.data ?? []).map((target) => (
                  <option key={target.id} value={target.id}>
                    {target.name}
                  </option>
                ))}
              </select>
              <select
                className={INPUT}
                value={version}
                onChange={(event) => setVersion(event.target.value as 'v2c' | 'v3')}
                aria-label="SNMP version"
              >
                <option value="v2c">SNMPv2c</option>
                <option value="v3">SNMPv3</option>
              </select>
              {version === 'v2c' ? (
                <input
                  className={INPUT}
                  value={community}
                  onChange={(event) => setCommunity(event.target.value)}
                  placeholder="Community secret"
                  type="password"
                  aria-label="Community secret"
                />
              ) : (
                <>
                  <input
                    className={INPUT}
                    value={username}
                    onChange={(event) => setUsername(event.target.value)}
                    placeholder="SNMPv3 username"
                    aria-label="SNMPv3 username"
                  />
                  <input
                    className={INPUT}
                    value={authKey}
                    onChange={(event) => setAuthKey(event.target.value)}
                    placeholder="Authentication key"
                    type="password"
                    aria-label="Authentication key"
                  />
                  <input
                    className={INPUT}
                    value={privacyKey}
                    onChange={(event) => setPrivacyKey(event.target.value)}
                    placeholder="Privacy key"
                    type="password"
                    aria-label="Privacy key"
                  />
                </>
              )}
              <Button
                onClick={() =>
                  profileMutation.mutate({
                    target_id: Number(targetId),
                    version,
                    port: 161,
                    interval_seconds: 300,
                    enabled: true,
                    ...(version === 'v2c'
                      ? { community }
                      : {
                          username,
                          auth_key: authKey || undefined,
                          privacy_key: privacyKey || undefined,
                          auth_protocol: authKey ? 'sha' : 'none',
                          privacy_protocol: privacyKey ? 'aes128' : 'none',
                        }),
                  })
                }
                disabled={!targetId || profileMutation.isPending}
              >
                Save profile
              </Button>
            </div>
            <ul className="mt-3 divide-y divide-border">
              {(profiles.data ?? []).map((profile) => (
                <li
                  key={profile.id}
                  className="flex flex-wrap items-center justify-between gap-2 py-2 text-body"
                >
                  <button
                    type="button"
                    className="text-left hover:underline"
                    onClick={() => setSelectedTarget(profile.target_id)}
                  >
                    {targetNames.get(profile.target_id) ?? `Target ${profile.target_id}`} ·{' '}
                    {profile.version} · {profile.enabled ? 'enabled' : 'disabled'}
                    {profile.last_error ? ` · ${profile.last_error}` : ''}
                  </button>
                  <Button
                    variant="secondary"
                    onClick={() => deleteProfileMutation.mutate(profile.id)}
                  >
                    Delete
                  </Button>
                </li>
              ))}
            </ul>
            {selectedTarget !== null ? (
              <div className="mt-3">
                <h3 className="text-label font-medium">Recent samples</h3>
                <ul className="mt-1 max-h-48 overflow-y-auto text-label">
                  {(samples.data ?? []).map((sample) => (
                    <li key={sample.id} className="border-b border-border py-1">
                      {new Date(sample.sampled_at).toLocaleString()} · CPU{' '}
                      {sample.cpu_pct === null ? '—' : `${sample.cpu_pct.toFixed(1)}%`} · memory{' '}
                      {sample.memory_pct === null ? '—' : `${sample.memory_pct.toFixed(1)}%`} ·
                      unknown OIDs {sample.unknown_oids_json.length}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </Card>

          <Card>
            <h2 className="mb-2 text-subsection-title">Pattern incidents</h2>
            <div className="grid gap-2 sm:grid-cols-2">
              <input
                className={INPUT}
                value={ruleName}
                onChange={(event) => setRuleName(event.target.value)}
                placeholder="Rule name"
                aria-label="Rule name"
              />
              <select
                className={INPUT}
                value={ruleSource}
                onChange={(event) => setRuleSource(event.target.value as 'trap' | 'syslog')}
              >
                <option value="syslog">Syslog</option>
                <option value="trap">SNMP trap</option>
              </select>
              <input
                className={`${INPUT} sm:col-span-2`}
                value={rulePattern}
                onChange={(event) => setRulePattern(event.target.value)}
                placeholder="Regular expression"
                aria-label="Pattern regular expression"
              />
              <select
                className={INPUT}
                value={ruleSeverity}
                onChange={(event) => setRuleSeverity(event.target.value as 'warning' | 'critical')}
              >
                <option value="warning">Warning</option>
                <option value="critical">Critical</option>
              </select>
              <Button
                onClick={() =>
                  ruleMutation.mutate({
                    name: ruleName,
                    source_kind: ruleSource,
                    pattern: rulePattern,
                    severity: ruleSeverity,
                    target_id: null,
                    enabled: true,
                  })
                }
                disabled={!ruleName || !rulePattern}
              >
                Create rule
              </Button>
            </div>
            <ul className="mt-3 divide-y divide-border">
              {(patterns.data ?? []).map((rule) => (
                <li
                  key={rule.id}
                  className="flex items-center justify-between gap-2 py-2 text-body"
                >
                  <span>
                    {rule.name} · {rule.source_kind} · {rule.severity}
                    <code className="ml-2 text-label text-muted">{rule.pattern}</code>
                  </span>
                  <Button variant="secondary" onClick={() => deleteRuleMutation.mutate(rule.id)}>
                    Delete
                  </Button>
                </li>
              ))}
            </ul>
          </Card>
        </div>

        <div className="grid gap-3 lg:grid-cols-2">
          <Card className="overflow-x-auto">
            <h2 className="mb-2 text-subsection-title">Recent syslog</h2>
            <table className="w-full text-body">
              <thead>
                <tr className="border-b border-border text-left text-label text-muted">
                  <th className="p-2">Time</th>
                  <th className="p-2">Source</th>
                  <th className="p-2">Severity</th>
                  <th className="p-2">Message</th>
                </tr>
              </thead>
              <tbody>
                {(syslog.data ?? []).map((event) => (
                  <tr key={event.id} className="border-b border-border last:border-0">
                    <td className="p-2 text-label">
                      {new Date(event.received_at).toLocaleTimeString()}
                    </td>
                    <td className="p-2">{event.source_ip}</td>
                    <td className="p-2">{event.severity}</td>
                    <td className="max-w-[420px] truncate p-2">{event.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          <Card className="overflow-x-auto">
            <h2 className="mb-2 text-subsection-title">Recent SNMP traps</h2>
            <table className="w-full text-body">
              <thead>
                <tr className="border-b border-border text-left text-label text-muted">
                  <th className="p-2">Time</th>
                  <th className="p-2">Source</th>
                  <th className="p-2">OID</th>
                  <th className="p-2">Evidence</th>
                </tr>
              </thead>
              <tbody>
                {(traps.data ?? []).map((trap) => (
                  <tr key={trap.id} className="border-b border-border last:border-0">
                    <td className="p-2 text-label">
                      {new Date(trap.received_at).toLocaleTimeString()}
                    </td>
                    <td className="p-2">{trap.source_ip}</td>
                    <td className="max-w-48 truncate p-2 font-mono text-label">
                      {trap.normalized_oid}
                    </td>
                    <td className="p-2 text-label">
                      {trap.recognized ? 'recognized' : 'unrecognized'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </div>
      </div>
    </AppLayout>
  )
}
