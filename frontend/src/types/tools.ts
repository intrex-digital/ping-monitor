/** The live channel messages and the tool runs they describe. */

export type ToolName = 'ping' | 'traceroute'

export type ToolEventName = 'started' | 'line' | 'hop' | 'finished' | 'failed'

export interface ToolEvent {
  readonly type: 'tool'
  readonly run_id: string
  readonly tool: ToolName
  readonly event: ToolEventName
  readonly address?: string
  readonly sequence?: number
  readonly hop?: number
  readonly outcome?: string
  readonly rtt_ms?: number | null
  readonly error?: string | null
  readonly reached?: boolean
}
