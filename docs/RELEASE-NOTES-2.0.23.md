# PulseMonitor 2.0.23

Published: 2027-01-01

## Changed

- Raised the default HTTP service-check response limit from 256 KiB to 1 MiB.
- Newly created HTTP checks include `max_response_bytes: 1048576`.
- HTTP response details now show whether the response was truncated.
- Existing HTTP checks with an explicit `max_response_bytes: 262144` keep that saved limit.
- Existing checks without `max_response_bytes` automatically use the new 1 MiB default.
- Responses larger than 1 MiB remain failed by the configured safety limit.

## Compatibility

- Existing HTTP check configurations are unchanged.
- To raise an existing explicit 256 KiB check, edit its JSON and set
  `max_response_bytes` to `1048576`.

## Installer

- Windows x64 installer: `PulseMonitor-Setup.exe`
- Size: 93,192,392 bytes
- SHA-256: `571BF2735DB9554F9F2F5314552A6E7ABBBE4543D3A6EFD937668F6E6D9E10A2`
- The executable is unsigned, so Windows SmartScreen may warn on first run.
