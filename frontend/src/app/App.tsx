/**
 * Application root.
 *
 * Routing, providers and the application shell arrive with their own tasks (TASK-020 onwards),
 * so for now this renders only enough to prove the toolchain and the build work.
 */
export function App() {
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col justify-center gap-2 p-8">
      <h1 className="text-3xl font-semibold">PingMonitor</h1>
      <p className="text-sm">Monitoring dashboard</p>
    </main>
  )
}
