import { createContext, useContext, useEffect, useState } from 'react'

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

export interface LiveControl {
  /** False pauses the socket without signing out or losing the current page. */
  readonly live: boolean
  readonly setLive: (live: boolean) => void
}

export interface LiveData {
  readonly snapshot: Snapshot | null
  readonly toolEvents: readonly ToolEvent[]
}

function isToolEvent(message: Record<string, unknown>): boolean {
  return message.type === 'tool'
}

/**
 * Opens the live channel and reconnects on its own.
 *
 * `enabled` is false for a component that is already inside a provider: the provider owns the
 * socket and the context hands it the same data, so a screen never opens a second connection.
 */
export function useLiveConnection(enabled: boolean, liveEnabled = true): LiveStatus {
  const [snapshot, setSnapshot] = useState<Snapshot | null>(null)
  const [toolEvents, setToolEvents] = useState<readonly ToolEvent[]>([])
  const [isConnected, setIsConnected] = useState(false)

  useEffect(() => {
    if (!enabled || !liveEnabled) {
      return
    }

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
      setIsConnected(false)
      if (timer !== undefined) {
        clearTimeout(timer)
      }
      connection?.close()
    }
  }, [enabled, liveEnabled])

  return { snapshot, toolEvents, isConnected }
}

export const LiveDataContext = createContext<LiveData | null>(null)
export const LiveConnectionContext = createContext<boolean | null>(null)
export const LiveControlContext = createContext<LiveControl>({
  live: true,
  setLive: () => undefined,
})

/** True while the live channel is open, from the shared provider. */
export function useLiveConnected(): boolean {
  const shared = useContext(LiveConnectionContext)
  const local = useLiveConnection(shared === null)
  return shared ?? local.isConnected
}

/** Pause or resume live updates from the shared provider. */
export function useLiveControl(): LiveControl {
  return useContext(LiveControlContext)
}

/**
 * The live status and tool output.
 *
 * Inside `LiveProvider` this is the shared connection. Outside it - a component rendered on its own
 * in a test - it falls back to a connection of its own, which keeps a single component testable
 * without wrapping it in the whole application shell.
 */
export function useLiveStatus(): LiveStatus {
  const data = useContext(LiveDataContext)
  const connected = useContext(LiveConnectionContext)
  const local = useLiveConnection(data === null)

  if (data === null) {
    return local
  }

  return {
    snapshot: data.snapshot,
    toolEvents: data.toolEvents,
    isConnected: connected ?? false,
  }
}

/** The key a provider uses to cache its context value without rebuilding it every render. */
export function liveDataKey(live: LiveStatus): readonly [Snapshot | null, readonly ToolEvent[]] {
  return [live.snapshot, live.toolEvents]
}
