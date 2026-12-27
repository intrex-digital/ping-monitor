# Development Rules

Rules for anyone, human or AI, who writes code for PulseMonitor.

## Project Documents

| File | Answers |
|---|---|
| `docs/PRD.md` | What we are building and why |
| `docs/ARCHITECTURE.md` | How it works |
| `docs/DESIGN.md` | How it looks and feels |
| `docs/DECISIONS.md` | Why technical choices were made |
| `docs/PROBE-TELEMETRY-AND-ALERTING.md` | The version 2 probe/rollup/alert design (proposed) |

Do not change a recorded decision without approval. See `DECISIONS.md`.

If the documents conflict, or a request goes against them, stop and ask. When behaviour changes, update the document in the same change.

For a new major feature, the documentation gate comes first: update the PRD, the architecture/design
document, the relevant ADRs and the test plan before changing code or schema. The version 2 probe and
alert design followed this rule; its schema migration is landed while the runtime remains marked as not
implemented.

## General

- Use TypeScript in the frontend and typed Python in the backend.
- Reuse existing code. Do not duplicate logic.
- Keep functions small, with one job each.
- Do not modify unrelated files.
- Do not build anything listed as out of scope in the PRD.
- Ask before adding a dependency. It must work offline on Windows and have a suitable licence.
- Do not leave dead code, debug prints or unexplained TODOs.

## Before Coding

1. Read the relevant documents.
2. Inspect the existing implementation.
3. For changes touching several layers or the database, write a short plan first.
4. State any assumption you make.

## Frontend

- No `any`. Enable TypeScript strict mode.
- Components do not call the API directly. Use `services/` through feature hooks.
- Put reusable UI in `components/` and feature code in `features/`.
- Use TanStack Query for server data. Do not copy it into local state.
- Follow `DESIGN.md`. Use its tokens, not hard-coded colours.
- Every data view has loading, empty and error states.
- Keep pages responsive and usable by keyboard.
- Do not load fonts, scripts or images from the internet.

## Backend

- Routes only handle requests and responses. Logic goes in `services/`.
- Database access goes only in `repositories/`.
- Windows networking calls go only in `network/`.
- Do not block the async event loop. Run ICMP and other blocking calls in a thread pool.
- A database or browser problem must never stop the monitor engine.
- Do not swallow exceptions. Log them with context.
- Store times in UTC.

## Database

- Every schema change has an Alembic migration.
- Never edit a migration that has been released.
- Use parameterised queries only.
- Paginate large lists. Queries on `ping_results` must filter by time.

## Security

- Never commit or log passwords, session tokens or database credentials.
- Validate all input on the server, including imported files.
- Check the session on every protected route and WebSocket.
- Never run shell commands built from user input.
- Run services with the least privilege needed.
- Treat host names and imported text as untrusted when displaying or exporting them.

## Testing

- Add tests for new logic. A bug fix includes a test that fails without it.
- Unit tests use a fake pinger and do not touch the real network.
- Run tests, lint and type checks before finishing.
- Fix failures. Do not skip or delete a test to make it pass.
- Say what was not tested, such as installer steps that need a clean Windows machine.

| Area | Tools |
|---|---|
| Backend | `pytest`, `ruff`, `mypy` |
| Frontend | `vitest`, `eslint`, `prettier`, `tsc --noEmit` |
| End to end | Playwright |

## Git

- Work directly on `main`. Do not create feature branches; the project owner keeps a single
  branch (changed 11 Dec 2026 at the owner's request).
- Make small commits, each with one purpose.
- Use descriptive messages, such as `feat: add TSV host import` or `fix: reset failure count on reply`.
- Do not commit build output, `.env` files or local configuration.

## Definition of Done

- The behaviour matches the PRD.
- Tests, lint and type checks pass.
- Errors are handled and logged.
- Documents are updated if needed.
