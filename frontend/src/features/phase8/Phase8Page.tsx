import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { AppLayout } from '@/app/AppLayout'
import { Button, Card, QueryErrors } from '@/components'
import { useTargets } from '@/features/targets/useTargets'
import {
  enrollAgent,
  fetchAgents,
  fetchBackupProfiles,
  fetchSnapshots,
  revokeAgent,
  runBackup,
  saveBackupProfile,
} from '@/services/phase8'

const INPUT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body'

export function Phase8Page() {
  const queryClient = useQueryClient()
  const targets = useTargets()
  const profiles = useQuery({
    queryKey: ['config-backup-profiles'],
    queryFn: fetchBackupProfiles,
  })
  const snapshots = useQuery({
    queryKey: ['config-snapshots'],
    queryFn: () => fetchSnapshots(),
  })
  const agents = useQuery({ queryKey: ['server-agents'], queryFn: fetchAgents })

  const [targetId, setTargetId] = useState('')
  const [profileName, setProfileName] = useState('')
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [hostKey, setHostKey] = useState('')
  const [vendor, setVendor] = useState<'cisco_ios' | 'cisco_nxos' | 'juniper_junos' | 'generic'>(
    'cisco_ios',
  )
  const [agentName, setAgentName] = useState('')
  const [agentPlatform, setAgentPlatform] = useState<'windows' | 'linux'>('linux')
  const [enrollmentToken, setEnrollmentToken] = useState('')
  const [error, setError] = useState<string | null>(null)

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ['config-backup-profiles'] })
    void queryClient.invalidateQueries({ queryKey: ['config-snapshots'] })
    void queryClient.invalidateQueries({ queryKey: ['server-agents'] })
  }
  const profileMutation = useMutation({
    mutationFn: saveBackupProfile,
    onSuccess: () => {
      setPassword('')
      setError(null)
      invalidate()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const runMutation = useMutation({
    mutationFn: runBackup,
    onSuccess: invalidate,
    onError: (cause: Error) => setError(cause.message),
  })
  const agentMutation = useMutation({
    mutationFn: enrollAgent,
    onSuccess: (enrollment) => {
      setEnrollmentToken(enrollment.enrollment_token)
      setError(null)
      invalidate()
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const revokeMutation = useMutation({
    mutationFn: revokeAgent,
    onSuccess: invalidate,
    onError: (cause: Error) => setError(cause.message),
  })

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-section-title">Configuration and agents</h1>
          <p className="text-label text-muted">
            Encrypted SSH backups and authenticated server health agents.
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
              resource: 'backup profiles',
              isError: profiles.isError,
              error: profiles.error,
              onRetry: () => void profiles.refetch(),
            },
            {
              resource: 'configuration snapshots',
              isError: snapshots.isError,
              error: snapshots.error,
              onRetry: () => void snapshots.refetch(),
            },
            {
              resource: 'server agents',
              isError: agents.isError,
              error: agents.error,
              onRetry: () => void agents.refetch(),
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
            <h2 className="mb-2 text-subsection-title">SSH configuration backup</h2>
            <div className="grid gap-2 sm:grid-cols-2">
              <select
                className={INPUT}
                value={targetId}
                onChange={(event) => setTargetId(event.target.value)}
                aria-label="Backup target"
              >
                <option value="">Choose target</option>
                {(targets.data ?? []).map((target) => (
                  <option key={target.id} value={target.id}>
                    {target.name}
                  </option>
                ))}
              </select>
              <input
                className={INPUT}
                value={profileName}
                onChange={(event) => setProfileName(event.target.value)}
                placeholder="Profile name"
                aria-label="Profile name"
              />
              <select
                className={INPUT}
                value={vendor}
                onChange={(event) =>
                  setVendor(
                    event.target.value as 'cisco_ios' | 'cisco_nxos' | 'juniper_junos' | 'generic',
                  )
                }
                aria-label="Network vendor"
              >
                <option value="cisco_ios">Cisco IOS</option>
                <option value="cisco_nxos">Cisco NX-OS</option>
                <option value="juniper_junos">Juniper Junos</option>
                <option value="generic">Generic</option>
              </select>
              <input
                className={INPUT}
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                placeholder="SSH username"
                aria-label="SSH username"
              />
              <input
                className={INPUT}
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="SSH password"
                type="password"
                aria-label="SSH password"
              />
              <textarea
                className="min-h-20 rounded-control border border-control-border bg-surface p-2 text-body sm:col-span-2"
                value={hostKey}
                onChange={(event) => setHostKey(event.target.value)}
                placeholder="Verified ssh-ed25519 or SHA256 host-key line"
                aria-label="Verified SSH host key"
              />
              <Button
                onClick={() =>
                  profileMutation.mutate({
                    target_id: Number(targetId),
                    name: profileName,
                    protocol: 'ssh',
                    vendor,
                    port: 22,
                    username,
                    password,
                    host_key: hostKey,
                    interval_seconds: 86400,
                    enabled: true,
                  })
                }
                disabled={!targetId || !profileName || !username || !password || !hostKey}
              >
                Save encrypted profile
              </Button>
            </div>
            <ul className="mt-3 divide-y divide-border">
              {(profiles.data ?? []).map((profile) => (
                <li
                  key={profile.id}
                  className="flex flex-wrap items-center justify-between gap-2 py-2 text-body"
                >
                  <span>
                    {profile.name} · {profile.vendor} ·{' '}
                    {profile.last_run_at
                      ? new Date(profile.last_run_at).toLocaleString()
                      : 'never run'}
                    {profile.last_error ? ` · ${profile.last_error}` : ''}
                  </span>
                  <Button variant="secondary" onClick={() => runMutation.mutate(profile.id)}>
                    Run backup
                  </Button>
                </li>
              ))}
            </ul>
          </Card>

          <Card>
            <h2 className="mb-2 text-subsection-title">Server agents</h2>
            <div className="grid gap-2 sm:grid-cols-2">
              <select
                className={INPUT}
                value={targetId}
                onChange={(event) => setTargetId(event.target.value)}
                aria-label="Agent target"
              >
                <option value="">Choose target</option>
                {(targets.data ?? []).map((target) => (
                  <option key={target.id} value={target.id}>
                    {target.name}
                  </option>
                ))}
              </select>
              <input
                className={INPUT}
                value={agentName}
                onChange={(event) => setAgentName(event.target.value)}
                placeholder="Agent name"
                aria-label="Agent name"
              />
              <select
                className={INPUT}
                value={agentPlatform}
                onChange={(event) => setAgentPlatform(event.target.value as 'windows' | 'linux')}
              >
                <option value="linux">Linux</option>
                <option value="windows">Windows</option>
              </select>
              <Button
                onClick={() =>
                  agentMutation.mutate({
                    target_id: Number(targetId),
                    name: agentName,
                    platform: agentPlatform,
                    agent_version: '1.0.0',
                  })
                }
                disabled={!targetId || !agentName}
              >
                Enroll agent
              </Button>
            </div>
            {enrollmentToken ? (
              <p className="mt-3 break-all rounded-control border border-border p-2 font-mono text-label">
                Enrollment token: {enrollmentToken}
              </p>
            ) : null}
            <ul className="mt-3 divide-y divide-border">
              {(agents.data ?? []).map((agent) => (
                <li
                  key={agent.id}
                  className="flex flex-wrap items-center justify-between gap-2 py-2 text-body"
                >
                  <span>
                    {agent.name} · {agent.platform} · {agent.status} · v{agent.agent_version}
                  </span>
                  {agent.status !== 'revoked' ? (
                    <Button variant="secondary" onClick={() => revokeMutation.mutate(agent.id)}>
                      Revoke
                    </Button>
                  ) : null}
                </li>
              ))}
            </ul>
          </Card>
        </div>

        <Card className="overflow-x-auto">
          <h2 className="mb-2 text-subsection-title">Configuration snapshots</h2>
          <table className="w-full text-body">
            <thead>
              <tr className="border-b border-border text-left text-label text-muted">
                <th className="p-2">Captured</th>
                <th className="p-2">Status</th>
                <th className="p-2">SHA-256</th>
                <th className="p-2">Diff</th>
              </tr>
            </thead>
            <tbody>
              {(snapshots.data ?? []).map((snapshot) => (
                <tr key={snapshot.id} className="border-b border-border last:border-0">
                  <td className="p-2">{new Date(snapshot.captured_at).toLocaleString()}</td>
                  <td className="p-2">{snapshot.status}</td>
                  <td className="max-w-48 truncate p-2 font-mono text-label">{snapshot.sha256}</td>
                  <td className="max-w-[360px] truncate p-2 text-label">
                    {snapshot.diff_from_previous ? 'Changed' : 'Initial or unchanged'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    </AppLayout>
  )
}
