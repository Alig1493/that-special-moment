import logging

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import BoardItem
from app.domain import boards as boards_domain
from app.domain.thumbnails import (
    EXAMPLE_IMAGES,
    example_upload_url,
    sanitize_default_board,
)

logger = logging.getLogger(__name__)


def seed_example_board_if_empty(session: Session) -> None:
    """Sanitize the default board and seed examples when it has no items."""
    if not settings.seed_example_board:
        return

    sanitize_default_board(session)

    item_count = session.scalar(
        select(func.count())
        .select_from(BoardItem)
        .where(BoardItem.board_id == boards_domain.DEFAULT_BOARD_ID)
    )
    if item_count and item_count > 0:
        return

    seeded = 0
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
        seeded += 1

    if seeded:
        logger.info("Seeded default mood board with %s example images", seeded)
