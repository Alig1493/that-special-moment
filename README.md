# That Special Moment

Collect wedding inspiration — upload photos, paste reel URLs, and build a visual mood board that captures your vibe.

## Quick start

```bash
cp .env.example .env   # optional: add OPENROUTER_API_KEY for AI features
./init.sh              # install deps, boot backend + frontend, smoke test
```

| Service  | URL |
|----------|-----|
| Frontend | http://localhost:5173 |
| Backend  | http://localhost:8000 |
| OpenAPI  | http://localhost:8000/docs |

## Verify

```bash
./scripts/verify.sh    # typecheck, lint, unit tests, e2e
```

## Docs

- [Runbook](docs/RUNBOOK.md) — prerequisites, troubleshooting, deployment notes
- [Architecture](docs/ARCHITECTURE.md) — system design
- [Product specs](docs/product-specs/) — MVP scope and acceptance criteria

## Stack

FastAPI + React (Vite/TypeScript) + SQLite. See [docs/TECH_STACK.md](docs/TECH_STACK.md).
