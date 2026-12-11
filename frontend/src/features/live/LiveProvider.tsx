import { useMemo } from 'react'
import type { ReactNode } from 'react'

import { LiveConnectionContext, LiveDataContext, useLiveStatus } from './liveStore'
import type { LiveData } from './liveStore'

/**
 * One live connection for the whole application.
 *
 * The dashboard, the tools screen, the host detail page and the top bar's indicator all read from
 * this, so opening a screen does not open another socket and the indicator cannot disagree with the
 * table it sits above.
 */
export function LiveProvider({ children }: { children: ReactNode }) {
  const live = useLiveStatus()
  const data = useMemo<LiveData>(
    () => ({ snapshot: live.snapshot, toolEvents: live.toolEvents }),
    [live.snapshot, live.toolEvents],
  )

  return (
    <LiveConnectionContext.Provider value={live.isConnected}>
      <LiveDataContext.Provider value={data}>{children}</LiveDataContext.Provider>
    </LiveConnectionContext.Provider>
  )
}
