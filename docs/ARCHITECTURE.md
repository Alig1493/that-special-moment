# ARCHITECTURE.md — wedding mood board app

## Overview

FastAPI backend + React SPA. Users upload wedding inspiration images, paste reel URLs, and build a
visual mood board. OpenRouter vision runs optionally for vibe tags; image generation is phase 2.

## Layer diagram

```
┌─────────────────────────────────────────────────────────────┐
│  frontend/ (React + Vite)                                  │
│  pages · components · api client (generated from OpenAPI)   │
└───────────────────────────┬─────────────────────────────────┘
                            │ HTTP / JSON / multipart
┌───────────────────────────▼─────────────────────────────────┐
│  backend/app/api/          HTTP routes (thin controllers)    │
└───────────────────────────┬─────────────────────────────────┘
                            │ validated schemas only
┌───────────────────────────▼─────────────────────────────────┐
│  backend/app/domain/       use cases (boards, uploads)      │
└───────┬───────────────────────────────────────┬─────────────┘
        │                                       │
┌───────▼──────────────┐            ┌───────────▼────────────┐
│  backend/app/services/│            │  backend/app/db/       │
│  storage, openrouter, │            │  SQLAlchemy models +   │
│  reel_metadata        │            │  session               │
└───────────────────────┘            └────────────────────────┘

Cross-cutting (imported by api/domain only, never by db):
  backend/app/schemas/   Pydantic — parse all external input/output here
  backend/app/logging/   structured logging setup
```

## Layer rules

| Layer | Owns | Must not |
|-------|------|----------|
| `api/` | Route definitions, status codes, call domain | Business logic, direct DB queries, raw dict bodies |
| `domain/` | Board/upload workflows, orchestration | HTTP concerns, OpenRouter HTTP details |
| `services/` | Filesystem storage, OpenRouter client, Open Graph fetch | Route or SQLAlchemy session management |
| `db/` | Models, migrations, queries | HTTP or external API calls |
| `schemas/` | Request/response shapes, validation | Side effects |
| `frontend/` | UI, client state, API calls via typed client | Backend business rules |

**Dependency rule:** dependencies point inward — `api → domain → (services | db)`. `schemas` is imported
by all layers but never imports from them. `frontend` talks to `api` only over HTTP.

## Boundary / parse rule

- **HTTP in:** every request body, query param, and uploaded file metadata is parsed into a Pydantic
  model in `schemas/` at the `api/` boundary before reaching `domain/`.
- **HTTP out:** domain returns schema types or primitives; `api/` serializes them. No raw ORM models
  cross the HTTP boundary.
- **DB out:** rows are mapped to domain objects or schemas in `db/` or `domain/` — never passed as
  untyped dicts downstream.
- **OpenRouter out:** JSON responses are parsed into typed schema objects in `services/openrouter.py`
  before domain consumes them.
- **Frontend in:** API responses are typed from `frontend/src/api/types.ts` (generated from OpenAPI).

## Project invariants

- Uploaded files land under `data/uploads/` only; paths stored in DB are relative.
- Image generation calls must use fast OpenRouter models; requests exceeding 30s are cancelled.
- Reel URLs in MVP: store URL + best-effort Open Graph thumbnail; no Instagram API dependency.
- No auth in MVP — anonymous session id in cookie/localStorage; auth is post-MVP.

## Frontend / UI

- **Stack:** React + Vite + TypeScript, Tailwind CSS + shadcn/ui (npm build step).
- **Style:** consumer-grade wedding planner — soft romantic palette (cream, blush, sage), mobile-first.
- **Reference page:** `frontend/src/pages/BoardPage.tsx` (upload + grid mood board).
- Design rules live in `.cursor/rules/frontend-design.mdc`.

## API Contract

- **Source of truth:** FastAPI auto-generated OpenAPI from route annotations (`backend/app/`).
- **Committed spec:** `docs/openapi.json` — regenerate with `./scripts/export-schema.sh`.
- **Frontend types:** `openapi-typescript` writes `frontend/src/api/types.ts`.
- **Drift check:** `scripts/verify.sh` section [2/4] re-exports and diffs the spec; fail if stale.

## External services

| Service | Purpose | Required for MVP |
|---------|---------|------------------|
| OpenRouter | Vision tags (optional), image gen (phase 2) | No — uploads work without it |
| Local filesystem | Image storage | Yes |
