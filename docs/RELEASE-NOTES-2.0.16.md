# PulseMonitor 2.0.16

Published: 2026-12-30

## Fixed

- Fix setup startup failure by checking the selected install directory without expanding Inno
  Setup's `{app}` constant before it is initialized.

## Verification

- The installer builds successfully and the packaged executable reports version 2.0.16.
- Installer size: 92,488,720 bytes. SHA-256:
  `C4F93A7641C4DAB5117BCE1C71C89FCB69D0FB79A5818855D22F74CA77668BD0`.
- The OUI registry refresh could not verify TLS, so the installer retains the bundled OUI data.
- A clean-VM installation/upgrade check was not performed.
