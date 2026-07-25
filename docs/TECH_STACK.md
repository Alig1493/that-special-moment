# Tech stack

confirmed: true
mode: agent_recommended

# Rationale: FastAPI + React fits upload-heavy mood-board UX and OpenRouter integration; SQLite + local files keeps MVP fast to ship (2026-07-22).

| Layer      | Choice | Notes |
|------------|--------|-------|
| Backend    | Python 3.12 + FastAPI | File uploads, async reel URL fetch, OpenRouter client |
| Frontend   | React + Vite + TypeScript | Mood board grid, drag-and-drop, multi-file upload |
| Database   | SQLite + SQLAlchemy | Boards, assets, session metadata for MVP |
| Storage    | Local filesystem (`data/uploads/`) | No cloud object storage for MVP |
| Services   | OpenRouter | Vision model for vibe/tags; flash image gen for mood-only synthesis; Pro model when couple headshots are included |
| Reel URLs  | Open Graph + link storage | Paste URLs; best-effort thumbnail; full reel parsing deferred |

## MVP constraints (from product)

- **Input:** paste reel URLs + upload image files
- **Output:** mood board
- **Image speed:** under 30s (upload-based MVP is instant; AI gen gated to fast models only)
- **Mock assets:** user-uploaded images (no pre-built fixture library for MVP)
