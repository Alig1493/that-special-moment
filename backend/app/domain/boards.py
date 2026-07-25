import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Base, Board, BoardItem
from app.db.session import get_engine
from app.domain import couple as couple_domain
from app.domain.thumbnails import resolve_item_thumbnail
from app.schemas import BoardItemResponse, BoardResponse, SynthesizeResponse
from app.services import image_synthesis, storage

DEFAULT_BOARD_ID = "default"
DEFAULT_BOARD_TITLE = "My Mood Board"


def init_db() -> None:
    Base.metadata.create_all(bind=get_engine())


def ensure_default_board(session: Session) -> Board:
    board = session.get(Board, DEFAULT_BOARD_ID)
    if board is None:
        board = Board(id=DEFAULT_BOARD_ID, title=DEFAULT_BOARD_TITLE)
        session.add(board)
        session.commit()
        session.refresh(board)
    return board


def _raw_item_to_response(item: BoardItem) -> BoardItemResponse:
    return BoardItemResponse(
        id=item.id,
        kind=item.kind,
        source_url=item.source_url,
        asset_id=item.asset_id,
        thumbnail_url=item.thumbnail_url,
    )


def _item_to_response(item: BoardItem) -> BoardItemResponse:
    return BoardItemResponse(
        id=item.id,
        kind=item.kind,
        source_url=item.source_url,
        asset_id=item.asset_id,
        thumbnail_url=resolve_item_thumbnail(item),
    )


def get_default_board(session: Session) -> BoardResponse:
    board = ensure_default_board(session)
    items = session.scalars(
        select(BoardItem).where(BoardItem.board_id == board.id).order_by(BoardItem.created_at)
    ).all()
    return BoardResponse(
        id=board.id,
        title=board.title,
        items=[_item_to_response(item) for item in items],
    )


def add_image_item(
    session: Session,
    board_id: str,
    asset_id: str,
    thumbnail_url: str | None = None,
) -> BoardItemResponse:
    ensure_default_board(session)
    if not thumbnail_url:
        thumbnail_url = storage.find_upload_url_for_asset(asset_id)
    item = BoardItem(
        id=str(uuid.uuid4()),
        board_id=board_id,
        kind="image",
        asset_id=asset_id,
        thumbnail_url=thumbnail_url,
        created_at=datetime.now(UTC).isoformat(),
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    return _raw_item_to_response(item)


def _cleanup_item_uploads(item: BoardItem) -> None:
    if item.kind == "image" and item.asset_id and not item.asset_id.startswith("example-"):
        storage.delete_upload_for_asset(item.asset_id)
        return

    if (
        item.kind == "reel_url"
        and item.thumbnail_url
        and item.thumbnail_url.startswith("/uploads/")
    ):
        storage.delete_upload_for_url(item.thumbnail_url)


def delete_item(session: Session, board_id: str, item_id: str) -> None:
    item = session.get(BoardItem, item_id)
    if item is None or item.board_id != board_id:
        raise ItemNotFoundError()

    _cleanup_item_uploads(item)
    session.delete(item)
    session.commit()


def clear_board_items(session: Session, board_id: str) -> None:
    """Remove every item from a board and delete associated non-example uploads."""
    items = session.scalars(select(BoardItem).where(BoardItem.board_id == board_id)).all()
    for item in items:
        _cleanup_item_uploads(item)
        session.delete(item)
    session.commit()


def add_reel_item(
    session: Session,
    board_id: str,
    source_url: str,
    thumbnail_url: str | None = None,
) -> BoardItemResponse:
    ensure_default_board(session)
    item = BoardItem(
        id=str(uuid.uuid4()),
        board_id=board_id,
        kind="reel_url",
        source_url=source_url,
        thumbnail_url=thumbnail_url,
        created_at=datetime.now(UTC).isoformat(),
    )
    session.add(item)
    session.commit()
    session.refresh(item)
    return _raw_item_to_response(item)


class ItemNotFoundError(Exception):
    """Raised when a board item id does not exist on the requested board."""


class NoSynthesizableImagesError(Exception):
    """Raised when the board has no thumbnail URLs usable for synthesis."""


class InvalidItemIdsError(Exception):
    """Raised when one or more item_ids are not on the requested board."""


async def collect_couple_headshot_references() -> tuple[list[dict], tuple[str, ...]]:
    refs: list[dict] = []
    roles: list[str] = []
    for role in ("bride", "groom"):
        url = couple_domain.headshot_url(role)
        if not url:
            continue
        ref = await image_synthesis.resolve_image_reference(url)
        if ref is not None:
            refs.append(ref)
            roles.append(role)
    return refs, tuple(roles)


async def collect_image_references(items: list[BoardItemResponse]) -> list[dict]:
    refs: list[dict] = []
    for item in items:
        if not item.thumbnail_url:
            continue
        ref = await image_synthesis.resolve_image_reference(item.thumbnail_url)
        if ref is not None:
            refs.append(ref)
    return refs


async def synthesize_default_board(session: Session, item_ids: list[str]) -> SynthesizeResponse:
    board = get_default_board(session)
    board_item_ids = {item.id for item in board.items}
    invalid = set(item_ids) - board_item_ids
    if invalid:
        raise InvalidItemIdsError()

    selected_items = [item for item in board.items if item.id in item_ids]
    couple_refs, subject_roles = await collect_couple_headshot_references()
    board_refs = await collect_image_references(selected_items)
    refs = couple_refs + board_refs
    if not refs:
        raise NoSynthesizableImagesError()

    image_bytes, prompt = await image_synthesis.generate_synthesized_image(
        refs,
        subject_reference_count=len(couple_refs),
        subject_roles=subject_roles,
    )
    stored_filename = storage.save_synthesized_image(image_bytes)
    return SynthesizeResponse(
        image_url=f"/uploads/{stored_filename}",
        prompt_used=prompt,
    )


def add_image_to_default_board(asset_id: str, thumbnail_url: str | None = None) -> None:
    """Called from upload domain after a file is stored."""
    from app.db.session import get_session_factory

    init_db()
    session = get_session_factory()()
    try:
        existing = session.scalar(
            select(BoardItem.id)
            .where(
                BoardItem.board_id == DEFAULT_BOARD_ID,
                BoardItem.asset_id == asset_id,
            )
            .limit(1)
        )
        if existing:
            return
        resolved_url = thumbnail_url or storage.find_upload_url_for_asset(asset_id)
        add_image_item(session, DEFAULT_BOARD_ID, asset_id, resolved_url)
    finally:
        session.close()
