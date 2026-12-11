/**
 * The hook the screens import.
 *
 * It re-exports from `liveStore` so a screen never imports the provider component, which keeps the
 * module free of JSX and fast refresh happy.
 */
export { useLiveConnected, useLiveStatus } from './liveStore'
export type { LiveStatus } from './liveStore'
