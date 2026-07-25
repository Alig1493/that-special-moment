from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db.session import get_session
from app.domain import reels as reels_domain
from app.schemas import BoardItemResponse, ReelUrlBulkCreate, ReelUrlBulkResponse, ReelUrlCreate

router = APIRouter(prefix="/api/reels", tags=["reels"])


@router.post("", response_model=BoardItemResponse, status_code=201)
@router.post("/items", response_model=BoardItemResponse, status_code=201)
async def add_reel(
    body: ReelUrlCreate,
    session: Session = Depends(get_session),
) -> BoardItemResponse:
    return await reels_domain.add_reel_url(session, str(body.url))


@router.post("/bulk", response_model=ReelUrlBulkResponse)
async def add_reels_bulk(
    body: ReelUrlBulkCreate,
    session: Session = Depends(get_session),
) -> ReelUrlBulkResponse:
    return await reels_domain.add_reel_urls_bulk(session, body.urls)
