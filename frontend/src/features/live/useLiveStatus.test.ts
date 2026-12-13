import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useLiveConnection, useLiveStatus } from './useLiveStatus'

class FakeSocket {
  static instances: FakeSocket[] = []

  onopen: (() => void) | null = null
  onmessage: ((event: MessageEvent<string>) => void) | null = null
  onclose: (() => void) | null = null
  closed = false

  constructor(readonly url: string) {
    FakeSocket.instances.push(this)
  }

  close() {
    this.closed = true
  }

  deliver(payload: unknown) {
    this.onmessage?.({ data: JSON.stringify(payload) } as MessageEvent<string>)
  }
}

function latest(): FakeSocket {
  const socket = FakeSocket.instances.at(-1)
  if (socket === undefined) {
    throw new Error('no socket was opened')
  }
  return socket
}

const SNAPSHOT = {
  at: '2026-12-11T10:00:00Z',
  hosts: [{ host_id: 1, state: 'up', rtt_ms: 12, failures: 0 }],
}

describe('useLiveStatus', () => {
  beforeEach(() => {
    FakeSocket.instances = []
    vi.useFakeTimers()
    vi.stubGlobal('WebSocket', FakeSocket)
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.unstubAllGlobals()
  })

  it('opens the socket on the same host as the page', () => {
    renderHook(() => useLiveStatus())

    expect(latest().url).toBe(`ws://${window.location.host}/api/live`)
  })

  it('reports a connection once the socket opens', () => {
    const { result } = renderHook(() => useLiveStatus())
    expect(result.current.isConnected).toBe(false)

    act(() => {
      latest().onopen?.()
    })

    expect(result.current.isConnected).toBe(true)
  })

  it('closes the socket while live is paused and reconnects on resume', () => {
    const { rerender } = renderHook(({ live }) => useLiveConnection(true, live), {
      initialProps: { live: true },
    })
    const paused = latest()

    rerender({ live: false })
    expect(paused.closed).toBe(true)
    expect(latest()).toBe(paused)

    rerender({ live: true })
    expect(latest()).not.toBe(paused)
  })

  it('keeps the newest snapshot', () => {
    const { result } = renderHook(() => useLiveStatus())

    act(() => {
      latest().deliver(SNAPSHOT)
    })

    expect(result.current.snapshot?.hosts[0]?.state).toBe('up')
  })

  it('ignores a frame it cannot read, because the next one is complete', () => {
    const { result } = renderHook(() => useLiveStatus())

    act(() => {
      latest().onmessage?.({ data: 'not json' } as MessageEvent<string>)
      latest().deliver(SNAPSHOT)
    })

    expect(result.current.snapshot?.hosts).toHaveLength(1)
  })

  it('reconnects after a second when the connection drops', () => {
    const { result } = renderHook(() => useLiveStatus())
    act(() => {
      latest().onopen?.()
    })

    act(() => {
      latest().onclose?.()
    })
    expect(result.current.isConnected).toBe(false)

    act(() => {
      vi.advanceTimersByTime(1000)
    })

    expect(FakeSocket.instances).toHaveLength(2)
  })

  it('waits longer after each failed attempt', () => {
    renderHook(() => useLiveStatus())

    // First drop: one second, and not a millisecond sooner.
    act(() => {
      latest().onclose?.()
    })
    act(() => {
      vi.advanceTimersByTime(999)
    })
    expect(FakeSocket.instances).toHaveLength(1)
    act(() => {
      vi.advanceTimersByTime(1)
    })
    expect(FakeSocket.instances).toHaveLength(2)

    // Second drop: two seconds, so the one second that was enough before no longer is.
    act(() => {
      latest().onclose?.()
    })
    act(() => {
      vi.advanceTimersByTime(1000)
    })
    expect(FakeSocket.instances).toHaveLength(2)
    act(() => {
      vi.advanceTimersByTime(1000)
    })
    expect(FakeSocket.instances).toHaveLength(3)
  })

  it('starts over after a successful connection', () => {
    renderHook(() => useLiveStatus())

    act(() => {
      latest().onclose?.()
    })
    act(() => {
      vi.advanceTimersByTime(1000)
    })
    act(() => {
      latest().onopen?.()
    })
    act(() => {
      latest().onclose?.()
    })
    act(() => {
      vi.advanceTimersByTime(1000)
    })

    expect(FakeSocket.instances).toHaveLength(3)
  })

  it('closes the socket when the screen goes away', () => {
    const { unmount } = renderHook(() => useLiveStatus())
    const socket = latest()

    unmount()

    expect(socket.closed).toBe(true)
  })
})
