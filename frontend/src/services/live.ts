/** The live status socket. Components reach it through the `useLiveStatus` hook. */

import type { Snapshot } from '@/types/monitoring'

export interface LiveHandlers {
  onSnapshot: (snapshot: Snapshot) => void
  onOpen: () => void
  onClose: () => void
}

export interface LiveConnection {
  close: () => void
}

/** The same host and port as the page, so the cookie travels and no CORS is involved. */
export function liveUrl(location: Location = window.location): string {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws'
  return `${scheme}://${location.host}/api/live`
}

export function connectLive(handlers: LiveHandlers): LiveConnection {
  const socket = new WebSocket(liveUrl())

  socket.onopen = () => {
    handlers.onOpen()
  }

  socket.onmessage = (event: MessageEvent<string>) => {
    try {
      handlers.onSnapshot(JSON.parse(event.data) as Snapshot)
    } catch {
      // A frame that cannot be read is dropped; the next snapshot a second later is complete on
      // its own, so there is nothing to recover.
    }
  }

  socket.onclose = () => {
    handlers.onClose()
  }

  return {
    close: () => {
      socket.onclose = null
      socket.close()
    },
  }
}
