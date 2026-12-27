# PulseMonitor 1.9.9

Adds multi-device batch entry to **+ Add Host**, a Console device picker to **+ Add Target**, and refreshed documentation across the in-app manual, User Guide, and `README.md`.

## What changed

- **Multi-Device `+ Add Host` (`HostFormDialog.tsx`):**
  - Added an **Add more** button in the Add Host dialog to queue multiple devices (`Device #1`, `Device #2`, …) with individual **Remove** controls and submit them together.
- **Console Device Picker in `+ Add Target` (`TargetFormDialog.tsx`):**
  - Added **Pick from Console device list (optional)** to auto-fill `Description`, `Host or IP`, and `Site` (from `Group`) from existing Console hosts, while marking hosts already present in Targets.
- **Updated Documentation (`content.ts`, `USER-GUIDE.md`, `README.md`):**
  - Updated the bilingual in-app `/docs` manual (`EN` & `BN`), `docs/USER-GUIDE.md`, and `README.md` with all 13 network & lookup tools, mechanisms, HTTPS setup, and operational workflows.

## Verification

- Frontend: `tsc --noEmit`, `eslint .`, `vitest run` (`21` test files, `82/82` passed), and `vite build` passed.
- Packaged version is `1.9.9` (`installer/output/PulseMonitor-Setup.exe`).
