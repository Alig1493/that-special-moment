# RUNBOOK.md — wedding mood board app

## Prerequisites

- **OS:** Linux or macOS locally
- **Tools:** [uv](https://docs.astral.sh/uv/) (Python), Node.js 20+, npm
- **Env:** copy `.env.example` → `.env` — only `OPENROUTER_API_KEY` is optional for MVP
- **Image synthesis:** `OPENROUTER_IMAGE_MODEL` (mood-only) and `OPENROUTER_SUBJECT_IMAGE_MODEL` (when bride/groom headshots are set) — see `.env.example`
- **Data dirs:** `data/uploads/` created automatically; SQLite at `data/app.db` (when wired)

## Running locally

```bash
# One-shot boot + smoke test (leaves servers running)
./init.sh

# Or: boot and stream logs until Ctrl+C
./scripts/run.sh
```

**Healthy startup looks like:**

- `init.sh` prints `Smoke test passed.`
- Backend log: `Uvicorn running on http://127.0.0.1:8000`
- Frontend log: `Local: http://127.0.0.1:5173/`
- `curl http://127.0.0.1:8000/health` → `{"status":"ok"}`

**URLs:**

| Service  | URL |
|----------|-----|
| Frontend | http://localhost:5173 |
| Backend  | http://localhost:8000 |
| OpenAPI  | http://localhost:8000/docs |

## Checking logs

```bash
tail -f data/backend.log data/frontend.log
```

Look for stack traces, 5xx responses, or upload errors mentioning `data/uploads/`.

## Stopping the app

```bash
pkill -f "uvicorn app.main:app"
pkill -f "vite"
```

Or Ctrl+C if using `./scripts/run.sh`.

## Verification

```bash
./init.sh          # ensure app is running
./scripts/verify.sh
```

## Deploying (future — Docker + PaaS)

Target: Docker Compose on Railway/Render/Fly.

1. Build images for `backend/` (uvicorn) and `frontend/` (vite build → nginx static)
2. Set env vars from `.env.example` in the platform dashboard
3. Mount persistent volume for `data/uploads/` and `data/app.db`
4. Health check: `GET /health`
5. Verify: hit frontend URL, upload a test image, confirm grid renders

Not wired in MVP scaffold — document updated when deploy files land.

## Regenerating API contract

```bash
chmod +x scripts/export-schema.sh
./scripts/export-schema.sh
git add docs/openapi.json frontend/src/api/types.ts
```
