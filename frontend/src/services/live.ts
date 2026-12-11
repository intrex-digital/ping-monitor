/** The live channel. Components reach it through the `useLiveStatus` hook. */

import { notifyUnauthorized } from './sessionEvents'

/** The close code the server uses when the session or the origin is not acceptable. */
const POLICY_VIOLATION = 1008

export interface LiveHandlers {
  onMessage: (message: Record<string, unknown>) => void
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
      handlers.onMessage(JSON.parse(event.data) as Record<string, unknown>)
    } catch {
      // A frame that cannot be read is dropped; the next status snapshot a second later is
      // complete on its own.
    }
  }

  socket.onclose = (event: CloseEvent) => {
    // A policy close is not a network blip: the socket was refused because the session ended, so
    // reconnecting would just be refused again. Ask for a password instead.
    if (event?.code === POLICY_VIOLATION) {
      notifyUnauthorized()
    }
    handlers.onClose()
  }

  return {
    close: () => {
      socket.onclose = null
      socket.close()
    },
  }
}
