from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import Field
from sqlalchemy.orm import Session

from app.config import openrouter_key_config_hint, settings
from app.db.session import get_session
from app.domain import board_export
from app.domain import boards as boards_domain
from app.schemas import (
    BoardImportResponse,
    BoardItemCreate,
    BoardItemResponse,
    BoardResponse,
    SynthesizeRequest,
    SynthesizeResponse,
)
from app.services import image_synthesis

router = APIRouter(prefix="/api/boards", tags=["boards"])


class AddBoardItemRequest(BoardItemCreate):
    thumbnail_url: str | None = Field(default=None)


@router.on_event("startup")
def init_boards_on_startup() -> None:
    from app.db.session import get_session_factory

    boards_domain.init_db()
    session = get_session_factory()()
    try:
        boards_domain.ensure_default_board(session)
        from app.domain.seed import seed_example_board_if_empty

        seed_example_board_if_empty(session)
    finally:
        session.close()


@router.get("/default", response_model=BoardResponse)
def get_default_board(session: Session = Depends(get_session)) -> BoardResponse:
    return boards_domain.get_default_board(session)


@router.post("/default/items", response_model=BoardItemResponse, status_code=201)
def add_default_board_item(
    body: AddBoardItemRequest,
    session: Session = Depends(get_session),
) -> BoardItemResponse:
    if body.kind == "image":
        if not body.asset_id:
            raise HTTPException(status_code=400, detail="asset_id is required for image items")
        return boards_domain.add_image_item(
            session,
            boards_domain.DEFAULT_BOARD_ID,
            body.asset_id,
            body.thumbnail_url,
        )
    if body.kind == "reel_url":
        if not body.source_url:
            raise HTTPException(status_code=400, detail="source_url is required for reel_url items")
        return boards_domain.add_reel_item(
            session,
            boards_domain.DEFAULT_BOARD_ID,
            body.source_url,
            body.thumbnail_url,
        )
    raise HTTPException(status_code=400, detail="kind must be image or reel_url")


@router.get("/default/export")
def export_default_board(session: Session = Depends(get_session)) -> Response:
    zip_bytes = board_export.export_board_zip(session, boards_domain.DEFAULT_BOARD_ID)
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="mood-board.zip"'},
    )


@router.post("/default/import", response_model=BoardImportResponse)
async def import_default_board(
    file: UploadFile = File(...),
    session: Session = Depends(get_session),
) -> BoardImportResponse:
    content = await file.read()
    try:
        return board_export.import_board_zip(session, boards_domain.DEFAULT_BOARD_ID, content)
    except board_export.BoardImportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/default/items", status_code=204)
def clear_default_board_items(session: Session = Depends(get_session)) -> None:
    boards_domain.clear_board_items(session, boards_domain.DEFAULT_BOARD_ID)


@router.delete("/default/items/{item_id}", status_code=204)
def delete_default_board_item(
    item_id: str,
    session: Session = Depends(get_session),
) -> None:
    try:
        boards_domain.delete_item(session, boards_domain.DEFAULT_BOARD_ID, item_id)
    except boards_domain.ItemNotFoundError:
        raise HTTPException(status_code=404, detail="Board item not found") from None


@router.post("/default/synthesize", response_model=SynthesizeResponse)
async def synthesize_default_board(
    body: SynthesizeRequest,
    session: Session = Depends(get_session),
) -> SynthesizeResponse:
    if not settings.openrouter_api_key:
        raise HTTPException(status_code=503, detail=openrouter_key_config_hint())

    try:
        return await boards_domain.synthesize_default_board(session, body.item_ids)
    except boards_domain.InvalidItemIdsError:
        raise HTTPException(
            status_code=400,
            detail="One or more item_ids are not on this board",
        ) from None
    except boards_domain.NoSynthesizableImagesError:
        raise HTTPException(
            status_code=400,
            detail=(
                "Selected items have no synthesizable images — "
                "choose photos or reel links with thumbnails"
            ),
        ) from None
    except image_synthesis.ImageSynthesisTimeout as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from None
    except image_synthesis.ImageSynthesisError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
