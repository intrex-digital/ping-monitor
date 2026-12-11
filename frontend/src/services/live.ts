/** The live channel. Components reach it through the `useLiveStatus` hook. */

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
