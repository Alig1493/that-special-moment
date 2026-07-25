#!/usr/bin/env bash
# verify.sh — typecheck, lint, tests, e2e gate
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "==> [1/4] Static analysis / typecheck"
# ruff: Python lint-as-type hygiene; pyright: static types; tsc: frontend types
cd backend && uv run ruff check app tests
uv run pyright app tests
cd "$ROOT/frontend" && npm run typecheck

echo "==> [2/4] Lint + custom invariants"
cd "$ROOT/backend" && uv run ruff format --check app tests
# OpenAPI contract drift — regenerate and diff. Run scripts/export-schema.sh to fix.
TMP_OPENAPI="$(mktemp)"
uv run python - << PY
import json
from app.main import app

with open("$TMP_OPENAPI", "w") as f:
    json.dump(app.openapi(), f, indent=2)
    f.write("\n")
PY
if ! diff -q "$TMP_OPENAPI" "$ROOT/docs/openapi.json" >/dev/null 2>&1; then
  echo "API contract out of date — run ./scripts/export-schema.sh and commit docs/openapi.json"
  diff -u "$ROOT/docs/openapi.json" "$TMP_OPENAPI" || true
  rm -f "$TMP_OPENAPI"
  exit 1
fi
rm -f "$TMP_OPENAPI"
cd "$ROOT/frontend" && npm run lint

echo "==> [3/4] Unit tests"
cd "$ROOT/backend" && uv run pytest -q
# Frontend unit tests: not configured yet — no vitest suite in MVP scaffold

echo "==> [4/4] End-to-end (drive the running app as a user)"
# Playwright smoke tests — app must be running (init.sh starts it)
if ! curl -sf http://localhost:8000/health >/dev/null 2>&1; then
  echo "E2E requires running app — run ./init.sh first"
  exit 1
fi
cd "$ROOT/e2e" && npm test

echo "==> VERIFY PASSED"
