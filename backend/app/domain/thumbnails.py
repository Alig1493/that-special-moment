import logging
import shutil
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import ROOT_DIR, settings
from app.db.models import BoardItem
from app.domain import boards as boards_domain
from app.services import storage

logger = logging.getLogger(__name__)

FIXTURES_DIR = ROOT_DIR / "tests" / "fixtures" / "wedding"
SAMPLES_DIR = ROOT_DIR / "frontend" / "public" / "samples"

EXAMPLE_IMAGES: tuple[tuple[str, str], ...] = (
    ("example-garden-backdrop", "garden-backdrop.jpg"),
    ("example-wedding-cake", "wedding-cake.jpg"),
    ("example-wedding-dress", "wedding-dress.jpg"),
    ("example-table-vibe", "table-vibe.jpg"),
)

_EXAMPLE_ASSET_IDS = frozenset(asset_id for asset_id, _ in EXAMPLE_IMAGES)


def _fixture_source(fixture_name: str) -> Path | None:
    for directory in (FIXTURES_DIR, SAMPLES_DIR):
        candidate = directory / fixture_name
        if candidate.is_file():
            return candidate
    return None


def ensure_example_uploads() -> None:
    """Copy wedding fixture photos into uploads when missing."""
    settings.upload_dir.mkdir(parents=True, exist_ok=True)

    for asset_id, fixture_name in EXAMPLE_IMAGES:
        source = _fixture_source(fixture_name)
        if source is None:
            logger.warning(
                "Example fixture missing: %s (checked fixtures and samples)",
                fixture_name,
            )
            continue

        stored_name = f"{asset_id}{source.suffix.lower()}"
        destination = settings.upload_dir / stored_name
        if not destination.exists():
            shutil.copy2(source, destination)


def example_upload_url(asset_id: str) -> str | None:
    """Return the upload URL for a seeded example asset, copying the fixture if needed."""
    if asset_id not in _EXAMPLE_ASSET_IDS:
        return None

    for example_id, fixture_name in EXAMPLE_IMAGES:
        if example_id != asset_id:
            continue
        source = _fixture_source(fixture_name)
        if source is None:
            return None
        stored_name = f"{asset_id}{source.suffix.lower()}"
        destination = settings.upload_dir / stored_name
        if not destination.exists():
            settings.upload_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return f"/uploads/{stored_name}"

    return None


def resolve_item_thumbnail(item: BoardItem) -> str | None:
    """Resolve a board item thumbnail, deriving from asset_id when the stored URL is missing."""
    if item.kind == "reel_url":
        url = item.thumbnail_url
        if url and url.startswith("/uploads/") and not storage.upload_url_exists(url):
            return None
        return url

    if item.kind != "image":
        return item.thumbnail_url

    url = item.thumbnail_url
    if url and storage.upload_url_exists(url):
        return url

    if item.asset_id:
        derived = storage.find_upload_url_for_asset(item.asset_id)
        if derived and storage.upload_url_exists(derived):
            return derived

        example_url = example_upload_url(item.asset_id)
        if example_url:
            return example_url

    if url and url.startswith("/uploads/"):
        return None

    return url


def repair_board_thumbnails(session: Session) -> int:
    """Backfill thumbnail_url from asset_id or example fixtures."""
    items = session.scalars(
        select(BoardItem).where(BoardItem.board_id == boards_domain.DEFAULT_BOARD_ID)
    ).all()

    fixed = 0
    for item in items:
        if item.kind != "image":
            continue
        resolved = resolve_item_thumbnail(item)
        if resolved and resolved != item.thumbnail_url:
            item.thumbnail_url = resolved
            fixed += 1

    if fixed:
        session.commit()
        logger.info("Repaired %s board item thumbnail(s)", fixed)

    return fixed


def prune_unrecoverable_image_items(session: Session) -> int:
    """Remove image items whose upload files no longer exist."""
    items = session.scalars(
        select(BoardItem).where(BoardItem.board_id == boards_domain.DEFAULT_BOARD_ID)
    ).all()

    removed = 0
    for item in items:
        if item.kind != "image":
            continue
        if resolve_item_thumbnail(item):
            continue
        session.delete(item)
        removed += 1

    if removed:
        session.commit()
        logger.info("Removed %s unrecoverable board image item(s)", removed)

    return removed


def dedupe_board_items(session: Session) -> int:
    """Drop duplicate image items, keeping the earliest entry per asset_id."""
    items = session.scalars(
        select(BoardItem)
        .where(BoardItem.board_id == boards_domain.DEFAULT_BOARD_ID)
        .order_by(BoardItem.created_at)
    ).all()

    seen_asset_ids: set[str] = set()
    removed = 0
    for item in items:
        if item.kind != "image" or not item.asset_id:
            continue
        if item.asset_id in seen_asset_ids:
            session.delete(item)
            removed += 1
        else:
            seen_asset_ids.add(item.asset_id)

    if removed:
        session.commit()
        logger.info("Removed %s duplicate board item(s)", removed)

    return removed


def reset_default_board_to_examples(session: Session) -> None:
    """Seed the four example images on an empty default board."""
    ensure_example_uploads()

    for asset_id, _fixture_name in EXAMPLE_IMAGES:
        thumbnail_url = example_upload_url(asset_id)
        if not thumbnail_url:
            continue
        boards_domain.add_image_item(
            session,
            boards_domain.DEFAULT_BOARD_ID,
            asset_id,
            thumbnail_url,
        )

    logger.info("Seeded default mood board with %s example images", len(EXAMPLE_IMAGES))


def sanitize_default_board(session: Session) -> None:
    """Repair image thumbnails, drop broken image items, dedupe — never remove reel_url items."""
    boards_domain.ensure_default_board(session)
    ensure_example_uploads()

    prune_unrecoverable_image_items(session)
    repair_board_thumbnails(session)
    dedupe_board_items(session)

    item_count = session.scalar(
        select(func.count())
        .select_from(BoardItem)
        .where(BoardItem.board_id == boards_domain.DEFAULT_BOARD_ID)
    )
    if not item_count:
        reset_default_board_to_examples(session)
