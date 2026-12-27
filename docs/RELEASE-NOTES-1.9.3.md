# PulseMonitor 1.9.3

Fixes Windows Firewall blocking same-network access to the PulseMonitor web port after installation when the host's network adapter uses the `Public` Windows Firewall profile.

## What changed

- **Windows Firewall rule (`install-service.ps1`, `ADR-050`):**
  - Updated the installer's inbound TCP `PulseMonitor` rule from `profile=domain,private` to `profile=any` (`Domain`, `Private`, and `Public`) whenever PulseMonitor is installed on `0.0.0.0` or a non-loopback LAN address.
  - Loopback-only installs (`127.0.0.1`) continue to omit any inbound firewall rule.
- Includes all `1.9.2` organized/interactive Settings UI features, `1.9.1` installer HTTPS readiness fixes, and `1.9.0` default HTTPS (`ADR-048`) + topbar service toggle (`ADR-049`).

## Verification

- Confirmed `netsh.exe advfirewall firewall add rule name="PulseMonitor" dir=in action=allow protocol=TCP localport=<port> profile=any` matches `netsh` syntax on Windows 11.
- Backend, frontend, and installer script AST checks pass.
- Packaged version is `1.9.3`.
