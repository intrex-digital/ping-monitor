/**
 * One event for "the session is gone".
 *
 * A 401 from the API and a WebSocket closed with a policy violation both mean the same thing to the
 * person using the dashboard: they need to sign in again. Routing those two signals through one
 * browser event keeps `services/` free of router imports and keeps the reaction in one place.
 */
export const UNAUTHORIZED_EVENT = 'pingmonitor:unauthorized'

export function notifyUnauthorized(): void {
  window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
}
