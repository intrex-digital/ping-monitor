import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { AppLayout } from '@/app/AppLayout'
import { Button, Card, QueryErrors } from '@/components'
import {
  createBackup,
  fetchBackups,
  fetchHardening,
  restoreBackup,
  updateHardening,
  type HardeningStatus,
} from '@/services/phase12'

const INPUT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body'

export function Phase12Page() {
  const queryClient = useQueryClient()
  const hardening = useQuery({ queryKey: ['phase12-hardening'], queryFn: fetchHardening })
  const backups = useQuery({ queryKey: ['phase12-backups'], queryFn: fetchBackups })
  const [status, setStatus] = useState<HardeningStatus | null>(null)
  const [error, setError] = useState<string | null>(null)
  const effectiveStatus = status ?? hardening.data ?? null

  const saveMutation = useMutation({
    mutationFn: updateHardening,
    onSuccess: (next) => {
      setStatus(next)
      setError(null)
    },
    onError: (cause: Error) => setError(cause.message),
  })
  const backupMutation = useMutation({
    mutationFn: createBackup,
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['phase12-backups'] }),
    onError: (cause: Error) => setError(cause.message),
  })
  const restoreMutation = useMutation({
    mutationFn: restoreBackup,
    onSuccess: () => setError('Database restore completed or was queued by the service.'),
    onError: (cause: Error) => setError(cause.message),
  })

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-section-title">Updates and backup hardening</h1>
          <p className="text-label text-muted">
            Public exposure, firewall policy, encrypted database backups and log rotation.
          </p>
        </div>
        <QueryErrors
          items={[
            {
              resource: 'hardening settings',
              isError: hardening.isError,
              error: hardening.error,
              onRetry: () => void hardening.refetch(),
            },
            {
              resource: 'backups',
              isError: backups.isError,
              error: backups.error,
              onRetry: () => void backups.refetch(),
            },
          ]}
        />
        {error ? (
          <p role="alert" className="text-body text-status-down">
            {error}
          </p>
        ) : null}

        {effectiveStatus ? (
          <Card>
            <h2 className="mb-2 text-subsection-title">Hardening policy</h2>
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="flex items-center gap-2 text-label">
                <input
                  type="checkbox"
                  checked={effectiveStatus.public_status_enabled}
                  onChange={(event) =>
                    setStatus({
                      ...effectiveStatus,
                      public_status_enabled: event.target.checked,
                    })
                  }
                />
                Public status page enabled
              </label>
              <label className="flex items-center gap-2 text-label">
                <input
                  type="checkbox"
                  checked={effectiveStatus.public_profile_firewall_explicit}
                  onChange={(event) =>
                    setStatus({
                      ...effectiveStatus,
                      public_profile_firewall_explicit: event.target.checked,
                    })
                  }
                />
                Public firewall profile explicitly enabled
              </label>
              <label className="flex items-center gap-2 text-label">
                <input
                  type="checkbox"
                  checked={effectiveStatus.backup_enabled}
                  onChange={(event) =>
                    setStatus({ ...effectiveStatus, backup_enabled: event.target.checked })
                  }
                />
                Scheduled encrypted database backups
              </label>
              <input
                className={INPUT}
                type="number"
                min="1"
                max="720"
                value={effectiveStatus.backup_interval_hours}
                onChange={(event) =>
                  setStatus({
                    ...effectiveStatus,
                    backup_interval_hours: Number(event.target.value),
                  })
                }
                aria-label="Backup interval hours"
              />
              <input
                className={INPUT}
                type="number"
                min="1"
                max="365"
                value={effectiveStatus.backup_retention_count}
                onChange={(event) =>
                  setStatus({
                    ...effectiveStatus,
                    backup_retention_count: Number(event.target.value),
                  })
                }
                aria-label="Backup retention count"
              />
              <input
                className={INPUT}
                type="number"
                min="1024"
                max="104857600"
                value={effectiveStatus.log_max_bytes}
                onChange={(event) =>
                  setStatus({
                    ...effectiveStatus,
                    log_max_bytes: Number(event.target.value),
                  })
                }
                aria-label="Maximum log size"
              />
              <input
                className={INPUT}
                type="number"
                min="1"
                max="100"
                value={effectiveStatus.log_backup_count}
                onChange={(event) =>
                  setStatus({
                    ...effectiveStatus,
                    log_backup_count: Number(event.target.value),
                  })
                }
                aria-label="Rotated log file count"
              />
              <Button
                onClick={() => saveMutation.mutate(effectiveStatus)}
                disabled={saveMutation.isPending}
              >
                Save hardening policy
              </Button>
            </div>
          </Card>
        ) : null}

        <Card>
          <div className="mb-2 flex items-center justify-between gap-2">
            <h2 className="text-subsection-title">Encrypted database backups</h2>
            <Button
              variant="secondary"
              onClick={() => backupMutation.mutate()}
              disabled={backupMutation.isPending}
            >
              Create backup
            </Button>
          </div>
          <table className="w-full text-body">
            <thead>
              <tr className="border-b border-border text-left text-label text-muted">
                <th className="p-2">Created</th>
                <th className="p-2">Status</th>
                <th className="p-2">Size</th>
                <th className="p-2">Verified</th>
                <th className="p-2">SHA-256</th>
                <th className="p-2">Restore</th>
              </tr>
            </thead>
            <tbody>
              {(backups.data ?? []).map((backup) => (
                <tr key={backup.id} className="border-b border-border last:border-0">
                  <td className="p-2 text-label">{new Date(backup.created_at).toLocaleString()}</td>
                  <td className="p-2">{backup.status}</td>
                  <td className="p-2">{backup.size_bytes}</td>
                  <td className="p-2">{backup.verified ? 'yes' : 'no'}</td>
                  <td className="max-w-48 truncate p-2 font-mono text-label">{backup.sha256}</td>
                  <td className="p-2">
                    {backup.verified ? (
                      <Button
                        variant="secondary"
                        onClick={() => {
                          if (window.confirm('Restore this verified database backup?')) {
                            restoreMutation.mutate(backup.id)
                          }
                        }}
                      >
                        Restore
                      </Button>
                    ) : null}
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
