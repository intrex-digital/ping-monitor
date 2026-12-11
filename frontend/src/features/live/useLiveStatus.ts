import { useEffect, useState } from 'react'

import { connectLive } from '@/services/live'
import type { LiveConnection } from '@/services/live'
import type { Snapshot } from '@/types/monitoring'

const BASE_DELAY_MS = 1000
const MAX_DELAY_MS = 30_000

export interface LiveStatus {
  /** The newest snapshot, or null until the first message arrives. */
  readonly snapshot: Snapshot | null
  readonly isConnected: boolean
}

/**
 * Subscribes to the live status channel and reconnects on its own.
 *
 * The delay doubles from one second up to thirty, and drops back as soon as a connection opens, so a
 * server that is down for a while is not hammered and a brief blip recovers immediately.
 */
export function useLiveStatus(): LiveStatus {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [isConnected, setIsConnected] = useState(false)

  useEffect(() => {
    let isClosed = false
    let attempt = 0
    let timer: ReturnType<typeof setTimeout> | undefined
    let connection: LiveConnection | undefined

    function open() {
      connection = connectLive({
        onOpen: () => {
          attempt = 0
          setIsConnected(true)
        },
        onSnapshot: (next) => {
          setSnapshot(next)
        },
        onClose: () => {
          setIsConnected(false)
          if (isClosed) {
            return
          }

          const delay = Math.min(BASE_DELAY_MS * 2 ** attempt, MAX_DELAY_MS)
          attempt += 1
          timer = setTimeout(open, delay)
        },
      })
    }

    open()

    return () => {
      isClosed = true
      if (timer !== undefined) {
        clearTimeout(timer)
      }
      connection?.close()
    }
  }, [])

  return { snapshot, isConnected }
}
