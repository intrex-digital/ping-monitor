import { useMemo, useState } from 'react'
import type { ReactNode } from 'react'

import {
  LiveConnectionContext,
  LiveControlContext,
  LiveDataContext,
  useLiveConnection,
} from './liveStore'
import type { LiveControl, LiveData } from './liveStore'

/**
 * One live connection for the whole application.
 *
 * The dashboard, the tools screen, the host detail page and the top bar's indicator all read from
 * this, so opening a screen does not open another socket and the indicator cannot disagree with the
 * table it sits above. The top-bar control can close the socket without signing out.
 */
export function LiveProvider({ children }: { children: ReactNode }) {
  const [live, setLive] = useState(true)
  const connection = useLiveConnection(true, live)
  const data = useMemo<LiveData>(
    () => ({ snapshot: connection.snapshot, toolEvents: connection.toolEvents }),
    [connection.snapshot, connection.toolEvents],
  )
  const control = useMemo<LiveControl>(() => ({ live, setLive }), [live])

  return (
    <LiveControlContext.Provider value={control}>
      <LiveConnectionContext.Provider value={connection.isConnected}>
        <LiveDataContext.Provider value={data}>{children}</LiveDataContext.Provider>
      </LiveConnectionContext.Provider>
    </LiveControlContext.Provider>
  )
}
