# Security Requirements

Security is part of every task, not a step before release. Numbers marked *(proposed)* await the owner's approval.

## What We Protect

- The administrator password and sessions
- The list of hosts, which describes the network
- Database credentials and monitoring history
- The Windows machine the software runs on

**Main threats:** someone else on the network, a malicious website opened in the administrator's browser, a harmful import file, and a low-privilege user on the host machine.

## Authentication

- Every page's data, API and WebSocket requires a valid session. Only login is public.
- No default password. The installer requires one of at least 12 characters *(proposed)*.
- Store passwords only as Argon2id hashes.
- Session IDs are random, stored hashed, and replaced at login.
- Sessions expire after 12 hours *(proposed)* and end on logout or password change.
- Cookies are `HttpOnly` and `SameSite=Strict`, and `Secure` when HTTPS is used.
- After 5 failed logins, delay further attempts *(proposed)*. Do not reveal why a login failed.
- Password reset works only on the host machine, for a Windows administrator.
- Every login, failed login, block and logout is written to the audit log with the source address.
- The probe `GET /healthz` is the one deliberate exception to "everything needs a session": it answers
  only on loopback and tells another machine nothing (`404`).

## Authorization

- Version 1 has one administrator, so a valid session grants full access.
- Check it on the server. Hiding a button is not protection.
- Adding more users later requires roles to be designed first.

## Web Requests

- Check the `Origin` header on state-changing requests and WebSocket connections. *(Implemented:
  `app/core/http_guard.py` refuses a mismatch with 403; the WebSocket checks it too.)*
- Accept only expected `Host` header values, to block DNS rebinding. *(Implemented: an IP literal,
  `localhost`, the configured address, the machine name, or a name in `PINGMONITOR_EXTRA_HOSTS`.)*
- Do not enable cross-origin access. *(No CORS middleware is registered.)*
- Send a Content Security Policy, `X-Content-Type-Options: nosniff` and `frame-ancestors 'none'`.
  *(Implemented, with `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer` and a restrictive
  `Permissions-Policy`.)*
- Disable API documentation pages and debug output in production. *(Implemented: `/api/docs` and
  `/api/openapi.json` exist only when `PINGMONITOR_ENABLE_DOCS` is set; an installed copy never sets
  it.)*

## Secrets

- Never put secrets in frontend code, Git, logs, command lines or error messages.
  *(An unattended install passes the administrator password through `/PASSFILE`; the installer reads
  it into memory and writes only the temporary file the password-setting mode consumes. The caller
  should delete the file afterwards.)*
- `/view` and `GET /api/view` are deliberately public and read-only (ADR-018). They expose only the
  description, address, state, latency and loss of each host, never notes, groups or settings. Every
  management route stays behind the session.

### Planned version 2 probe and alert controls

- Targets, rules, maintenance windows and dependencies are administrator-only. The public view exposes
  only the four health states and the same limited columns.
- ICMP payload, TCP/UDP port, payload size, DF and DSCP are validated and bounded. Probes never run a
  shell command and never send arbitrary packet contents.
- A remote worker authenticates with a per-worker token or mTLS (ADR-024) and can claim only targets
  assigned to it. It cannot read rules, users or settings. Enrollment is not implemented in the first
  v2 stage.
- `probe_samples.error_detail` is truncated to 128 characters, control characters are removed, and no
  credentials or command lines are stored.
- Alert incidents and raw samples require a session; they are not part of the public endpoint.
- Retention deletes only whole partitions after rollups exist; a backup is required before the
  irreversible legacy-table drop.
- Generate a random database password and application key for each installation.
- Encrypt stored secrets with Windows DPAPI **and** restrict the file to administrators and the service account. Encryption alone does not stop other local users.
  *(Implemented: machine-scope DPAPI because the service runs as `LocalService`; the config folder is
  restricted with `icacls` to Administrators, SYSTEM and LocalService. The plaintext application
  password file that 1.0.x left behind is deleted on install.)*

## Database

- Listen on `127.0.0.1` only, with password authentication (`scram-sha-256`).
- The application uses its own limited role, never the `postgres` superuser.
- Use parameterised queries only.

## Input

- Validate every request body and parameter on the server, with length limits.
- A host address must be a valid IPv4 address or hostname.
- Never pass input to a shell.
- Render names and notes as text. Do not use `dangerouslySetInnerHTML`.
- Any future CSV export must neutralise values starting with `=`, `+`, `-` or `@`.

## File Uploads

| Check | Rule |
|---|---|
| Type | `.csv` or `.tsv`, and the content must parse as text |
| Size | 2 MB maximum *(proposed)* |
| Rows | 2,000 maximum *(proposed)* |
| Filename | Never used as a file path |
| Storage | Processed and not kept |

*Implemented: both limits are enforced in `services/importing.py`; a row whose name, group or notes
is longer than its column is rejected with a reason rather than truncated or crashed.*

## Abuse Limits

- Limit how many ping and traceroute tools run at once, their duration and packet count.
  *(Implemented: 1–20 packets, 30 hops, four concurrent runs; a fifth is `429`.)*
- Enforce a minimum ping interval of 1 second. *(Implemented: the settings model rejects a lower
  interval or retry with `422`.)*

## Windows Host

- Services run as `LocalService` and `NetworkService`, never `LocalSystem`.
- Standard users cannot modify program files, configuration or database files.
- Quote service paths.
- The firewall rule opens only the web port, on private and domain networks.

## Dependencies and Releases

- Pin dependency versions and run `pip-audit` and `npm audit` before each release.
- Keep bundled PostgreSQL and Python up to date.
- Code-sign the installer before public distribution.

## Logging

Record logins, failed logins, password changes, host changes, imports and tool use, with time and source IP. Never record passwords or session IDs.

*Implemented: `app/core/audit.py` writes one `key=value` line per action to the `pingmonitor.audit`
logger, which goes to the same rotating file as the rest of the service log. The source address is
the client the request came from; no password, token or connection string is ever included.*

## Known Limitation

Version 1 uses HTTP (ADR-010), so anyone able to capture network traffic can read the password and session. Use it only on a trusted network. Add HTTPS before any wider use.
