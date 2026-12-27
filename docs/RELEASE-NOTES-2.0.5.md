# PulseMonitor 2.0.5

Published: 2026-12-28

## Fixed

- New installations now ask for the first administrator's username and password. Upgrades retain
  the existing administrator username and prompt for a replacement password.
- Sign-in asks for an authenticator code only after the username and password are accepted and only
  when two-factor authentication is enabled for that account.
- Protected TOTP secrets are decrypted before verification.
- Directory-authenticated users can continue signing in after their local account is provisioned.
- The first administrator cannot be deleted, even when its username is not `admin`.

## Documentation

- Updated the English and Bangla installation guides with screenshots of the credentials form and
  the conditional authenticator-code step.

## Release artifact

Download `PulseMonitor-Setup.exe` and verify its SHA-256 digest before running it:

`35A3C9BDD2E243369AB3990E0C0FE73528E8329252E1FA6C59DAFC6EA5EDA21D`
