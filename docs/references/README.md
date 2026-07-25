# references/ — end-to-end testing

## Tool

**Playwright** (v1.49+) — JavaScript/TypeScript, headless Chromium.

Rationale: web UI mood board with file uploads and grid layout; Playwright handles multipart upload,
viewport resize, and visual assertions with minimal setup.

## Install

```bash
cd e2e && npm install && npx playwright install chromium
```

## Run e2e locally

1. Boot the app: `./init.sh` (starts backend :8000 and frontend :5173)
2. Run tests:

```bash
cd e2e && npm test
```

Or via verify gate: `./scripts/verify.sh` (section [4/4]).

## What e2e covers (MVP)

- Smoke: frontend loads, health API responds
- Upload flow: select files → thumbnails appear (when implemented)
- Grid layout: board renders image cards (when implemented)

## Agent automation

When driving the running app for verification:

- Use Playwright MCP or `cd e2e && npm test` — do not rely on code inspection alone for UI features.
- App must be running before e2e (`./init.sh` or `./scripts/run.sh`).
- Screenshots on failure land in `e2e/test-results/`.

## Config

- `e2e/playwright.config.ts` — base URL `http://localhost:5173`, backend API `http://localhost:8000`
- Timeout: 30s per test; upload tests use 10s assertion for speed requirement
