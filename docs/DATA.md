# DATA.md — upload storage contract

## Source

User-uploaded wedding inspiration images and reel URL metadata. No external dataset.

## Where the data lives

- `data/uploads/` — uploaded image files (gitignored)
- `data/app.db` — SQLite database for boards and asset metadata (gitignored, created at runtime)

## Schema — application tables (planned)

| Table | Column | Type | Meaning |
|-------|--------|------|---------|
| boards | id | TEXT PK | Board identifier |
| boards | title | TEXT | Display name |
| assets | id | TEXT PK | Uploaded file id |
| assets | filename | TEXT | Original filename |
| assets | path | TEXT | Relative path under data/uploads/ |
| board_items | id | TEXT PK | Item on a board |
| board_items | board_id | TEXT FK | Parent board |
| board_items | kind | TEXT | `image` or `reel_url` |
| board_items | source_url | TEXT | Reel/post URL when kind=reel_url |
| board_items | asset_id | TEXT FK | Linked upload when kind=image |

## Caveats

- Instagram/Pinterest may block Open Graph fetches — thumbnail is best-effort only.
- Do not commit files under `data/uploads/` or `data/app.db`.

## Non-negotiable answer rules

- All stored paths must be relative to project root.
- Uploaded filenames must be sanitized before writing to disk.
