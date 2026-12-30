import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import { AppLayout } from '@/app/AppLayout'
import { Button, Card, QueryErrors } from '@/components'
import { useCreateTarget } from '@/features/targets/useTargets'
import {
  calculateIpam,
  checkMailHealth,
  createReservation,
  deleteReservation,
  exportIpam,
  fetchAllocations,
  fetchReservations,
  importIpam,
  runDiscovery,
  wakeOnLan,
} from '@/services/phase6'
import type { IpamRange } from '@/services/phase6'

const INPUT = 'h-9 rounded-control border border-control-border bg-surface px-3 text-body'

export function NetworkUtilitiesPage() {
  const [notice, setNotice] = useState<{ kind: 'error' | 'success'; message: string } | null>(null)
  const [ipamCidr, setIpamCidr] = useState('192.168.1.0/24')
  const [ipamRange, setIpamRange] = useState<IpamRange | null>(null)
  const [discoveryCidr, setDiscoveryCidr] = useState('192.168.1.0/24')
  const [discoveryMethod, setDiscoveryMethod] = useState<'icmp' | 'tcp'>('icmp')
  const [discoveryPort, setDiscoveryPort] = useState('443')
  const [reservationAddress, setReservationAddress] = useState('')
  const [reservationName, setReservationName] = useState('')
  const [wolMac, setWolMac] = useState('')
  const [wolSubnet, setWolSubnet] = useState('192.168.1.0/24')
  const [mailDomain, setMailDomain] = useState('')
  const [dkimSelector, setDkimSelector] = useState('')
  const [blocklistIp, setBlocklistIp] = useState('')

  const reservations = useQuery({
    queryKey: ['ip-reservations', ipamCidr],
    queryFn: () => fetchReservations(ipamCidr),
  })
  const createTarget = useCreateTarget()
  const reportError = (cause: Error) => setNotice({ kind: 'error', message: cause.message })
  const clearNotice = () => setNotice(null)

  const ipamMutation = useMutation({
    mutationFn: calculateIpam,
    onSuccess: (range) => {
      setIpamRange(range)
      clearNotice()
    },
    onError: reportError,
  })
  const allocationMutation = useMutation({
    mutationFn: fetchAllocations,
    onError: reportError,
  })
  const reservationMutation = useMutation({
    mutationFn: createReservation,
    onSuccess: () => {
      setReservationAddress('')
      setReservationName('')
      clearNotice()
      void reservations.refetch()
    },
    onError: reportError,
  })
  const deleteReservationMutation = useMutation({
    mutationFn: deleteReservation,
    onSuccess: () => {
      clearNotice()
      void reservations.refetch()
    },
    onError: reportError,
  })
  const discoveryMutation = useMutation({
    mutationFn: () =>
      runDiscovery(
        discoveryCidr,
        discoveryMethod,
        discoveryMethod === 'tcp' ? Number(discoveryPort) : undefined,
      ),
    onError: reportError,
  })
  const wolMutation = useMutation({
    mutationFn: () => wakeOnLan(wolMac, wolSubnet),
    onSuccess: (result) =>
      setNotice({
        kind: 'success',
        message: `Wake-on-LAN sent to ${result.mac} on ${result.broadcast}.`,
      }),
    onError: reportError,
  })
  const mailMutation = useMutation({
    mutationFn: () =>
      checkMailHealth({
        domain: mailDomain,
        dkim_selector: dkimSelector || undefined,
        blocklist_ip: blocklistIp || undefined,
        include_blocklists: true,
      }),
    onError: reportError,
  })

  return (
    <AppLayout>
      <div className="flex flex-col gap-4">
        <div>
          <h1 className="text-section-title">Network utilities</h1>
          <p className="text-label text-muted">
            Run subnet discovery, quick IP calculations, Wake-on-LAN, and mail health checks.
          </p>
          <Link
            className="mt-1 inline-flex text-label text-primary underline hover:no-underline"
            to="/tools"
          >
            Open network diagnostics
          </Link>
        </div>

        <QueryErrors
          items={[
            {
              resource: 'IP reservations',
              isError: reservations.isError,
              error: reservations.error,
              onRetry: () => void reservations.refetch(),
            },
          ]}
        />
        {notice ? (
          <p
            role={notice.kind === 'error' ? 'alert' : 'status'}
            className={`text-body ${notice.kind === 'error' ? 'text-status-down' : 'text-status-up'}`}
          >
            {notice.message}
          </p>
        ) : null}
        {createTarget.error ? (
          <p role="alert" className="text-body text-status-down">
            Could not add discovered target: {createTarget.error.message}
          </p>
        ) : null}

        <div className="grid gap-3 lg:grid-cols-2">
          <Card>
            <h2 className="mb-2 text-subsection-title">IPAM quick tools</h2>
            <p className="mb-3 text-label text-muted">
              Calculate subnets and manage legacy reservations. Use{' '}
              <Link className="text-primary underline" to="/ipam">
                IP Address Management
              </Link>{' '}
              for managed prefixes, address records, assignments, and lease monitoring.
            </p>
            <div className="flex flex-wrap gap-2">
              <input
                className={`${INPUT} min-w-48`}
                value={ipamCidr}
                onChange={(event) => setIpamCidr(event.target.value)}
                aria-label="IPAM CIDR"
              />
              <Button
                variant="secondary"
                isLoading={ipamMutation.isPending || allocationMutation.isPending}
                onClick={() => {
                  ipamMutation.mutate(ipamCidr)
                  allocationMutation.mutate(ipamCidr)
                }}
              >
                Calculate
              </Button>
              <Button
                variant="secondary"
                onClick={() =>
                  void exportIpam(ipamCidr)
                    .then((blob) => {
                      const url = URL.createObjectURL(blob)
                      const link = document.createElement('a')
                      link.href = url
                      link.download = 'pingmonitor-ipam.csv'
                      link.click()
                      URL.revokeObjectURL(url)
                    })
                    .catch(reportError)
                }
              >
                Export CSV
              </Button>
              <label className="inline-flex h-9 cursor-pointer items-center rounded-control border border-control-border px-3 text-body">
                Import CSV
                <input
                  type="file"
                  accept=".csv,text/csv"
                  className="sr-only"
                  onChange={(event) => {
                    const file = event.target.files?.[0]
                    if (file) {
                      void importIpam(file)
                        .then((result) => {
                          setNotice({
                            kind: 'success',
                            message: `Imported ${result.imported} reservation(s); ${result.conflicts} conflict(s).`,
                          })
                          void reservations.refetch()
                        })
                        .catch(reportError)
                    }
                  }}
                />
              </label>
            </div>
            {ipamRange ? (
              <p className="mt-3 text-body text-muted">
                Network {ipamRange.network} · broadcast {ipamRange.broadcast} ·{' '}
                {ipamRange.usable_count} usable addresses
              </p>
            ) : null}
            {allocationMutation.data ? (
              <div className="mt-3 text-label text-muted">
                <p>
                  {allocationMutation.data.reserved_addresses.length} reservations ·{' '}
                  {allocationMutation.data.free_addresses.length} free ·{' '}
                  {allocationMutation.data.conflicts.length +
                    allocationMutation.data.reservation_conflicts.length}{' '}
                  conflicts
                </p>
              </div>
            ) : null}
            <div className="mt-3 flex flex-wrap gap-2">
              <input
                className={`${INPUT} min-w-36`}
                value={reservationAddress}
                onChange={(event) => setReservationAddress(event.target.value)}
                placeholder="Address"
                aria-label="Reservation address"
              />
              <input
                className={`${INPUT} min-w-36 flex-1`}
                value={reservationName}
                onChange={(event) => setReservationName(event.target.value)}
                placeholder="Reservation name"
                aria-label="Reservation name"
              />
              <Button
                variant="secondary"
                onClick={() =>
                  reservationMutation.mutate({
                    subnet: ipamCidr,
                    address: reservationAddress,
                    name: reservationName,
                    kind: 'reserved',
                  })
                }
                disabled={
                  !reservationAddress.trim() ||
                  !reservationName.trim() ||
                  reservationMutation.isPending
                }
              >
                Reserve
              </Button>
            </div>
            <ul className="mt-3 divide-y divide-border">
              {(reservations.data ?? []).map((reservation) => (
                <li
                  key={reservation.id}
                  className="flex items-center justify-between gap-2 py-2 text-body"
                >
                  <span>
                    {reservation.address} · {reservation.name}
                  </span>
                  <Button
                    variant="secondary"
                    onClick={() => deleteReservationMutation.mutate(reservation.id)}
                    disabled={deleteReservationMutation.isPending}
                  >
                    Remove
                  </Button>
                </li>
              ))}
            </ul>
          </Card>

          <Card>
            <h2 className="mb-2 text-subsection-title">Subnet discovery</h2>
            <div className="flex flex-wrap gap-2">
              <input
                className={`${INPUT} min-w-48`}
                value={discoveryCidr}
                onChange={(event) => setDiscoveryCidr(event.target.value)}
                aria-label="Discovery CIDR"
              />
              <select
                className={INPUT}
                value={discoveryMethod}
                onChange={(event) => setDiscoveryMethod(event.target.value as 'icmp' | 'tcp')}
                aria-label="Discovery method"
              >
                <option value="icmp">ICMP</option>
                <option value="tcp">TCP</option>
              </select>
              {discoveryMethod === 'tcp' ? (
                <input
                  className={`${INPUT} w-24`}
                  type="number"
                  min="1"
                  max="65535"
                  value={discoveryPort}
                  onChange={(event) => setDiscoveryPort(event.target.value)}
                  aria-label="Discovery port"
                />
              ) : null}
              <Button
                onClick={() => discoveryMutation.mutate()}
                disabled={discoveryMutation.isPending}
                isLoading={discoveryMutation.isPending}
              >
                Run bounded sweep
              </Button>
            </div>
            {discoveryMutation.data ? (
              <div className="mt-3">
                <p className="text-body">
                  {discoveryMutation.data.responsive_addresses} responsive of{' '}
                  {discoveryMutation.data.total_addresses}
                </p>
                <ul className="mt-2 max-h-56 overflow-y-auto text-label">
                  {discoveryMutation.data.results
                    .filter((row) => row.responsive)
                    .map((row) => (
                      <li key={row.address} className="border-b border-border py-1">
                        {row.address}
                        {row.hostname ? ` · ${row.hostname}` : ''}
                        {row.latency_ms !== null ? ` · ${row.latency_ms.toFixed(1)} ms` : ''}
                        {` · ${row.change_type}`}
                        <Button
                          variant="secondary"
                          className="ml-2 h-7"
                          onClick={() =>
                            createTarget.mutate({
                              name: row.hostname || row.address,
                              host_or_ip: row.address,
                              protocol: 'icmp',
                            })
                          }
                          disabled={createTarget.isPending}
                        >
                          Add target
                        </Button>
                      </li>
                    ))}
                </ul>
              </div>
            ) : null}
          </Card>
        </div>

        <Card>
          <h2 className="mb-2 text-subsection-title">Wake-on-LAN</h2>
          <div className="flex flex-wrap gap-2">
            <input
              className={`${INPUT} min-w-48`}
              value={wolMac}
              onChange={(event) => setWolMac(event.target.value)}
              placeholder="MAC address"
              aria-label="Wake-on-LAN MAC"
            />
            <input
              className={`${INPUT} min-w-48`}
              value={wolSubnet}
              onChange={(event) => setWolSubnet(event.target.value)}
              placeholder="Authorized subnet"
              aria-label="Wake-on-LAN subnet"
            />
            <Button
              variant="secondary"
              onClick={() => wolMutation.mutate()}
              disabled={!wolMac.trim() || wolMutation.isPending}
              isLoading={wolMutation.isPending}
            >
              Send magic packet
            </Button>
          </div>
        </Card>

        <Card>
          <h2 className="mb-2 text-subsection-title">Mail health</h2>
          <div className="flex flex-wrap gap-2">
            <input
              className={`${INPUT} min-w-48`}
              value={mailDomain}
              onChange={(event) => setMailDomain(event.target.value)}
              placeholder="example.com"
              aria-label="Mail health domain"
            />
            <input
              className={`${INPUT} w-36`}
              value={dkimSelector}
              onChange={(event) => setDkimSelector(event.target.value)}
              placeholder="DKIM selector"
              aria-label="DKIM selector"
            />
            <input
              className={`${INPUT} w-40`}
              value={blocklistIp}
              onChange={(event) => setBlocklistIp(event.target.value)}
              placeholder="Source IP"
              aria-label="Mail blocklist source IP"
            />
            <Button
              variant="secondary"
              onClick={() => mailMutation.mutate()}
              disabled={!mailDomain.trim() || mailMutation.isPending}
              isLoading={mailMutation.isPending}
            >
              Check mail health
            </Button>
          </div>
          {mailMutation.data ? (
            <div className="mt-3 grid gap-2 text-label sm:grid-cols-2 lg:grid-cols-4">
              {(['spf', 'dmarc'] as const).map((kind) => (
                <p key={kind} className="rounded-control border border-border p-2">
                  {kind.toUpperCase()}: {String(mailMutation.data?.[kind].status ?? 'unknown')}
                  {mailMutation.data?.partial ? ' · partial results' : ''}
                </p>
              ))}
              {mailMutation.data.dkim ? (
                <p className="rounded-control border border-border p-2">
                  DKIM: {String(mailMutation.data.dkim.status)}
                </p>
              ) : null}
              <p className="rounded-control border border-border p-2">
                Blocklists: {mailMutation.data.blocklists.length}
                {' · '}Sources: {mailMutation.data.sources.join(', ')}
              </p>
            </div>
          ) : null}
        </Card>
      </div>
    </AppLayout>
  )
}
