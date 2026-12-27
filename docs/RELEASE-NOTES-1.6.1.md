# PulseMonitor 1.6.1

Fix broken screenshots in the Docs section and serve bundled static files correctly.

## Root cause

The API catch-all served `index.html` for every non-API path. Only `/assets` had a static-file mount,
so requests such as `/docs/screen-targets.png` returned the SPA HTML and the browser showed a broken
image icon. The PNG files were present in the installed bundle.

## What changed

- The SPA catch-all now serves any existing file inside the static root.
- Paths outside the static root continue to fall back to `index.html`; `/api` paths still return API
  404s.
- Path traversal is rejected with the resolved-path boundary check.
- Docs screenshots now load from the installed application.

## Verification

- Request `/docs/screen-targets.png` returns `image/png`, not HTML.
- Docs page image elements load in the browser.
- Frontend typecheck/lint/tests/build pass.
- Packaged version is `1.6.1`.
