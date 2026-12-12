# Architecture Decisions

This records important technical decisions and why they were made.

**Status:** `Accepted` means it comes from the project requirements. `Proposed` means it was suggested during design and awaits the owner's approval.

**Changing a decision:** do not change one silently. Add a new ADR that replaces it, mark the old one `Superseded by ADR-xxx`, then update `ARCHITECTURE.md`.

---

## ADR-001: Windows only
**Status:** Accepted
**Decision:** Build version 1 for Windows.
**Reason:** It is a stated requirement.
**Consequence:** Windows APIs and services can be used directly. There is no Linux or macOS support.

## ADR-002: Python, React and PostgreSQL
**Status:** Accepted
**Decision:** Python backend; React, TypeScript, Vite and Tailwind CSS frontend; PostgreSQL database.
**Reason:** It is the chosen stack.
**Consequence:** The installer must ship the Python application and PostgreSQL.

## ADR-003: Web UI served by a background service
**Status:** Proposed
**Decision:** The interface opens in a browser. A desktop shortcut launches it. No Electron or native window.
**Reason:** One UI works locally and over the network, and monitoring does not depend on a window being open.
**Consequence:** No tray icon or desktop notifications in version 1.

## ADR-004: One backend process using FastAPI
**Status:** Proposed
**Decision:** The API, web files and monitor engine run in one FastAPI process.
**Reason:** FastAPI supports async work and WebSockets, and one process is simple to install and support.
**Consequence:** Restarting the web server also pauses monitoring.

## ADR-005: Windows ICMP API for ping and traceroute
**Status:** Proposed
**Decision:** Call `iphlpapi.dll` through `ctypes`. Do not use raw sockets or run `ping.exe`.
**Reason:** It does not need administrator rights and avoids starting a process for every ping.
**Consequence:** We maintain the `ctypes` code. Latency has millisecond resolution. TASK-005 to TASK-007 must confirm this approach.

## ADR-006: Bundled, private PostgreSQL
**Status:** Superseded by ADR-012
**Decision:** Install a dedicated instance as its own service, listening only on `127.0.0.1`.
**Reason:** The user installs nothing by hand, and any existing PostgreSQL is left untouched.
**Consequence:** The installer is larger, and we are responsible for PostgreSQL updates.

## ADR-007: Daily partitions and hourly summaries
**Status:** Proposed
**Decision:** Keep raw pings 7 days in daily partitions and hourly summaries 1 year. Do not use TimescaleDB.
**Reason:** Standard PostgreSQL meets the expected load without bundling an extension.
**Consequence:** Partition creation and cleanup are our code. Older data has hourly detail only.

## ADR-008: Down after three consecutive failures
**Status:** Proposed
**Decision:** After one failure, retry every 2 seconds. Mark Down after three failures and Up after one reply.
**Reason:** It avoids false alarms from a single lost packet and meets the 15-second detection target.
**Consequence:** Unstable hosts may switch state often. Thresholds are configurable.

## ADR-009: One local administrator account
**Status:** Proposed
**Decision:** Local login with an Argon2 password hash and server-side sessions. No external identity service.
**Reason:** The product runs offline and version 1 has one role.
**Consequence:** Multiple users would need new design. A password reset tool is needed on the host machine.

## ADR-010: HTTP in version 1
**Status:** Proposed
**Decision:** Serve the interface over HTTP.
**Reason:** Certificates for local IP addresses complicate installation.
**Consequence:** Passwords and sessions can be read on the network. Use only on a trusted network. Revisit before wider use.

## ADR-011: PyInstaller, WinSW and Inno Setup
**Status:** Accepted
**Decision:** Package with PyInstaller, run services with WinSW and build the installer with Inno Setup.
**Reason:** Together they produce one installer without requiring Python or Node.js on the target machine.
**Consequence:** Antivirus tools may flag unsigned builds. Code signing should be planned.

## ADR-012: PostgreSQL is hosted by WinSW as `LocalService`
**Status:** Accepted (12 December 2026). Supersedes ADR-006.
**Context:** 1.0.1 could not create its database on a real machine. PostgreSQL refuses to start under
an administrative token ("Execution of PostgreSQL by a user with administrative permissions is not
permitted"), and PostgreSQL 16 removed the built-in Windows service entry point, so neither
`pg_ctl start` nor `pg_ctl register` works from an elevated installer.
**Decision:** Run `postgres.exe` as the child of a second WinSW service, `PingMonitorDatabase`, with
the account set to `NT AUTHORITY\LocalService` through `sc.exe`. The application service declares a
dependency on it. Port and listen address live in `postgresql.conf`, not on a command line.
**Consequences:** The database survives a reboot. Both services run as `LocalService`, not
`NetworkService`; the account is configured and read back, because the shipped WinSW build ignores
`<serviceaccount>`. The installer owns PostgreSQL's lifecycle, including upgrades.

## ADR-013: HTTP security controls live at the edge
**Status:** Accepted (12 December 2026)
**Context:** `SECURITY.md` asked for a `Host` check, an `Origin` check, security headers and no API
documentation in production. Routes cannot carry that reliably, and the WebSocket needs the same
`Host` rule as HTTP.
**Decision:** One ASGI middleware (`app/core/http_guard.py`) validates `Host` (an IP literal or one of
this machine's names, on the configured port) and `Origin` on state-changing methods, and adds a
restrictive CSP plus `nosniff`, `frame-ancestors 'none'` and `Referrer-Policy`. Documentation URLs are
registered only when `PINGMONITOR_ENABLE_DOCS` is set. An unauthenticated `GET /healthz` answers only
on loopback, so the installer and a service manager can probe readiness without exposing database
state to the LAN.
**Consequences:** A reverse proxy in front of the product must be added to
`PINGMONITOR_EXTRA_HOSTS`, and its `Host` header must match. The probe is deliberately outside the
"everything needs a session" rule; it reveals nothing to another machine (`404`).

## ADR-014: The address setting is `0.0.0.0`, never blank
**Status:** Accepted (12 December 2026)
**Context:** `PRD.md` said "use the entered address, or the host computer's address if left blank";
`ARCHITECTURE.md` said a blank means `0.0.0.0`. Two documents, two behaviours, and the installer
implemented a third (a required field).
**Decision:** The wizard requires a valid IPv4 address that belongs to this machine, or `0.0.0.0`.
When a specific address is configured the process listens on it **and** on `127.0.0.1`, so the
shortcuts and the person at the machine always work. `0.0.0.0` covers every interface.
**Consequences:** The PRD wording changes (done in the same edit). A typo in the address is caught in
the wizard instead of becoming a service that will not bind.

## ADR-015: The PostgreSQL cluster is created by `LocalService`
**Status:** Accepted (12 December 2026)
**Context:** The installer is elevated, so `initdb` ran as an administrator while `postgres.exe` ran as
`NT AUTHORITY\LocalService`. PostgreSQL's documentation says: "initdb must be run as the user that will
own the server process, because the server needs to have access to the files and directories that
initdb creates." Setup stopped at the database step on real machines, and the failure dialog pointed at
`postgres.log`, which WinSW does not write.
**Decision:** On a fresh install, `initdb` runs through a one-shot Scheduled Task under
`NT AUTHORITY\LocalService`, with the superuser password in a file readable only by that account. If the
task cannot be created, the installer falls back to `initdb` as the administrator and then hands the
data directory to `LocalService` with `icacls /setowner`. An existing cluster left by 1.0.x is repaired
the same way. A failed start now reports the WinSW service log and the `initdb` output.
**Consequences:** The installer depends on the Scheduled Tasks module (present on every supported
Windows). Setup needs a moment longer. A data directory created by an older version is adopted rather
than re-created, so history survives an upgrade.

## ADR-016: Release artifacts are attached by API, not by `gh`
**Status:** Accepted (12 December 2026)
**Context:** The build machine has Git credentials in Windows Credential Manager but no GitHub CLI.
**Decision:** Releases are created and assets uploaded with the GitHub REST API using the stored
credential, passed to the process through the environment and never printed. The release is created
before the asset so a failed upload leaves a page that can be completed rather than a lost release.
**Consequences:** The credential needs `repo` scope. A 75 MB upload can outlive one agent session; the
uploader records progress and a re-run reuses the existing release and reports an already-uploaded
asset.

## ADR-017: Unattended installation uses a password file
**Status:** Accepted (12 December 2026)
**Context:** The installer is driven by a person in normal use, but automated verification and managed
rollouts need the same install without a wizard. The password must not appear on a command line, where
it would be visible to other processes and in the setup log.
**Decision:** `Setup.exe` accepts `/ADDRESS=`, `/PORT=` and `/PASSFILE=<path>`. The password is read
from the file into the installer's memory, written only to the temporary file the application's
`--set-admin-password` mode consumes, and never echoed. The same address, port and password checks the
wizard performs still run before anything is installed. `/VERYSILENT` is supported.
**Consequences:** The caller owns the password file and should delete it after setup. A log of the
setup command line contains the path, not the secret.

## ADR-018: Public read-only status page
**Status:** Accepted (12 December 2026)
**Context:** The console requires a session, but a wall display or a colleague on the same network
needs to know whether the monitored hosts are up. Giving them the administrator password is not
acceptable. The dashboard is a single-page application, so a second public screen can share the bundle.
**Decision:** `/` is a public SPA screen (the landing page; `/view` is an alias). It calls
`GET /api/view`, which has no session dependency and returns only the description, address, state,
latency, loss and when the state began. Notes, groups, settings, counters and every management
operation stay behind the session. The endpoint is read-only. **Go to Console** leads to `/console`,
which requires the session.
**Consequences:** Anyone who can reach the HTTP port can see the monitored hostnames and their state;
that is the point of the page, and it is documented in `SECURITY.md`. The page cannot add, edit, pause
or remove a host, reset statistics or read the outage log. Because the deployment is a local network
app over HTTP (ADR-010), the exposure is the same one the login page already has.
