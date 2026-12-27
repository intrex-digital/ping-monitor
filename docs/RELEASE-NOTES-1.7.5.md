# PulseMonitor 1.7.5

Fix missing RTT for intermediate traceroute and pathping hops.

## Root cause

Windows reports a TTL-expired response as an ICMP error. The result converter only attached
`round_trip_time` to successful echo replies, so every intermediate hop became an error with
`rtt_ms=None`. The destination was a normal reply and kept its RTT.

## What changed

- TTL-expired/error replies from a responder now keep their RTT.
- If Windows reports the API round-trip field as zero, the measured wall-clock round trip is used.
- Traceroute rows and Pathping min/avg/max/last now calculate from intermediate hop replies instead
  of showing `-` / `no RTT`.
- Existing status, address and loss behavior is unchanged.

## Verification

- New tests cover TTL-expired RTT and zero-value fallback.
- Tool/path engine tests pass.
- Packaged version is `1.7.5`.
