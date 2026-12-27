# PulseMonitor 1.9.11

## What's New

- **In-App GitHub Update Check & Updater**:
  - Added an **Application Updates** card under **Settings → Service & security** (and **All settings**).
  - Click **Check for updates** to compare your running version against the latest GitHub release, view release notes, and update directly:
    - **Source checkouts**: Pulls the latest code from GitHub (`git pull --ff-only`) and rebuilds the web UI automatically.
    - **Packaged Windows installations**: Downloads the latest `PulseMonitor-Setup.exe` from GitHub and serves/launches it for upgrade.
