#!/usr/bin/env bash
# Regenerate OpenAPI spec and frontend types from backend source.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "Exporting OpenAPI schema from FastAPI..."
cd backend
uv run python - << 'PY'
import json
from app.main import app

schema = app.openapi()
with open("../docs/openapi.json", "w") as f:
    json.dump(schema, f, indent=2)
    f.write("\n")
print("Wrote docs/openapi.json")
PY

echo "Generating TypeScript types..."
cd "$ROOT/frontend"
if [ ! -d node_modules ]; then npm install --silent; fi
npm run generate:api

echo "Done. Commit docs/openapi.json and frontend/src/api/types.ts if changed."
