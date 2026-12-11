import { useEffect, useState } from 'react'

import { connectLive } from '@/services/live'
import type { LiveConnection } from '@/services/live'
import type { Snapshot } from '@/types/monitoring'
import type { ToolEvent } from '@/types/tools'

const BASE_DELAY_MS = 1000
const MAX_DELAY_MS = 30_000
const MAX_TOOL_EVENTS = 500

export interface LiveStatus {
  /** The newest snapshot, or null until the first message arrives. */
  readonly snapshot: Snapshot | null
  /** Tool output, newest last, capped so a long run cannot grow without limit. */
  readonly toolEvents: readonly ToolEvent[]
  readonly isConnected: boolean
}

function isToolEvent(message: Record<string, unknown>): boolean {
  return message.type === 'tool'
}

/**
 * Subscribes to the live channel and reconnects on its own.
 *
 * The delay doubles from one second up to thirty, and drops back as soon as a connection opens, so a
 * server that is down for a while is not hammered and a brief blip recovers immediately.
 */
export function useLiveStatus(): LiveStatus {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [toolEvents, setToolEvents] = useState<readonly ToolEvent[]>([])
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
        onMessage: (message) => {
          if (isToolEvent(message)) {
            const event = message as unknown as ToolEvent
            setToolEvents((previous) => [...previous, event].slice(-MAX_TOOL_EVENTS))
            return
          }

          setSnapshot(message as unknown as Snapshot)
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

  return { snapshot, toolEvents, isConnected }
}
