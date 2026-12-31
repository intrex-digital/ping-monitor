# PulseMonitor 2.0.22

Published: 2027-01-01

## Changed

- HTTP service-check failures now report the actual response status and expected range.
- HTTP result details now show the final URL, redirect count, response bytes, required keyword
  presence and forbidden keyword presence.
- Newly created HTTP checks accept status 200-499 by default.
- Existing HTTP checks keep their saved expected status range. Edit the JSON and set
  `expected_status_max` to `499` to accept 403/404 responses.
- A 500+ response remains a failed HTTP expectation.

## Compatibility

- Existing HTTP check configurations are unchanged.
- Existing checks with `expected_status_max: 399` still reject 403/404 responses.

## Installer

- Windows x64 installer: `PulseMonitor-Setup.exe`
- Size: 93,181,797 bytes
- SHA-256: `1F6A915A267C384E1BD7CB2EF058FAAD20D534CCBEA4E63C9B02942DB8C2C131`
- The executable is unsigned, so Windows SmartScreen may warn on first run.
