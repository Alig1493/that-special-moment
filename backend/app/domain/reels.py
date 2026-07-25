from pydantic import HttpUrl, ValidationError
from sqlalchemy.orm import Session

from app.domain import boards as boards_domain
from app.schemas import BoardItemResponse, ReelUrlBulkFailure, ReelUrlBulkResponse
from app.services.link_thumbnail import resolve_link_thumbnail


def _normalize_url(url: str) -> tuple[str | None, str | None]:
    trimmed = url.strip()
    if not trimmed:
        return None, "URL is empty"
    try:
        return str(HttpUrl(trimmed)), None
    except ValidationError:
        return None, "Enter a valid http or https URL"


async def add_reel_url(session: Session, url: str) -> BoardItemResponse:
    boards_domain.init_db()
    thumbnail_url = await resolve_link_thumbnail(url)
    return boards_domain.add_reel_item(
        session,
        boards_domain.DEFAULT_BOARD_ID,
        url,
        thumbnail_url,
    )


async def add_reel_urls_bulk(session: Session, urls: list[str]) -> ReelUrlBulkResponse:
    added: list[BoardItemResponse] = []
    failed: list[ReelUrlBulkFailure] = []

    for raw_url in urls:
        normalized, reason = _normalize_url(raw_url)
        if normalized is None:
            failed.append(
                ReelUrlBulkFailure(url=raw_url.strip() or raw_url, reason=reason or "Invalid URL")
            )
            continue
        try:
            item = await add_reel_url(session, normalized)
            added.append(item)
        except Exception as exc:  # noqa: BLE001 — per-url failure must not abort the batch
            failed.append(ReelUrlBulkFailure(url=normalized, reason=str(exc)))

    return ReelUrlBulkResponse(added=added, failed=failed)
