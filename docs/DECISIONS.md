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
**Status:** Proposed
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
**Status:** Proposed
**Decision:** Package with PyInstaller, run services with WinSW and build the installer with Inno Setup.
**Reason:** Together they produce one installer without requiring Python or Node.js on the target machine.
**Consequence:** Antivirus tools may flag unsigned builds. Code signing should be planned.
