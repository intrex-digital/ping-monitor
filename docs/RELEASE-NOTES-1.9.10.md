# PulseMonitor 1.9.10

## What's New

- **Multi-Select Console Device Picker in `+ Add Target`**:
  - Upgraded the **Pick from Console device list (optional)** dropdown in `+ Add Target` into a searchable multi-select checkbox list with **Select all**, **Clear**, and `already in Targets` badges.
  - Selecting **1** Console device auto-fills `Description`, `Host or IP`, and `Site`.
  - Selecting **multiple** Console devices hides single-device fields and creates a target for each selected device (`Add N targets`) using shared protocol, interval, timeout, payload, and alert override settings while preserving each device's own Console group as `Site` (unless overridden).
