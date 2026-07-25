import io
import json
import logging
import zipfile
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import BoardItem
from app.domain import boards as boards_domain
from app.schemas import BoardImportResponse, BoardItemResponse
from app.services import storage

logger = logging.getLogger(__name__)

MANIFEST_FILENAME = "board-export.json"
MANIFEST_VERSION = 1
MAX_IMPORT_ZIP_BYTES = 50 * 1024 * 1024
ALLOWED_ZIP_IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".gif", ".webp"})


class ExportManifestItem(BaseModel):
    kind: Literal["image", "reel_url"]
    source_url: str | None = None
    thumbnail_url: str | None = None
    image_file: str | None = None
    thumbnail_file: str | None = None
    created_at: str | None = None


class ExportManifest(BaseModel):
    version: int = MANIFEST_VERSION
    exported_at: str
    items: list[ExportManifestItem] = Field(default_factory=list)


class BoardImportError(Exception):
    """Raised when an import file is invalid."""


def _local_upload_bytes(thumbnail_url: str | None) -> tuple[bytes, str] | None:
    path = storage.upload_path_for_url(thumbnail_url) if thumbnail_url else None
    if path is None or not path.is_file():
        return None
    return path.read_bytes(), path.suffix.lower() or ".jpg"


def _image_bytes_for_item(item: BoardItem) -> tuple[bytes, str] | None:
    if item.kind != "image":
        return None

    if item.thumbnail_url and item.thumbnail_url.startswith("/uploads/"):
        local = _local_upload_bytes(item.thumbnail_url)
        if local is not None:
            return local

    if item.asset_id:
        url = storage.find_upload_url_for_asset(item.asset_id)
        if url:
            return _local_upload_bytes(url)

    return None


def _zip_entry_name(prefix: str, index: int, suffix: str) -> str:
    safe_suffix = suffix if suffix in ALLOWED_ZIP_IMAGE_SUFFIXES else ".jpg"
    return f"{prefix}/{index:03d}{safe_suffix}"


def export_board_zip(session: Session, board_id: str) -> bytes:
    boards_domain.ensure_default_board(session)
    items = session.scalars(
        select(BoardItem).where(BoardItem.board_id == board_id).order_by(BoardItem.created_at)
    ).all()

    manifest_items: list[ExportManifestItem] = []
    buffer = io.BytesIO()

    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        image_index = 0
        thumb_index = 0

        for item in items:
            manifest_item = ExportManifestItem(
                kind=item.kind,  # type: ignore[arg-type]
                source_url=item.source_url,
                thumbnail_url=item.thumbnail_url,
                created_at=item.created_at,
            )

            if item.kind == "image":
                payload = _image_bytes_for_item(item)
                if payload is not None:
                    content, suffix = payload
                    entry = _zip_entry_name("images", image_index, suffix)
                    archive.writestr(entry, content)
                    manifest_item.image_file = entry
                    image_index += 1
                else:
                    logger.warning(
                        "Skipping missing image file during export",
                        extra={"board_id": board_id, "item_id": item.id, "asset_id": item.asset_id},
                    )

            elif item.kind == "reel_url":
                if item.thumbnail_url and item.thumbnail_url.startswith("/uploads/"):
                    payload = _local_upload_bytes(item.thumbnail_url)
                    if payload is not None:
                        content, suffix = payload
                        entry = _zip_entry_name("thumbnails", thumb_index, suffix)
                        archive.writestr(entry, content)
                        manifest_item.thumbnail_file = entry
                        thumb_index += 1

            manifest_items.append(manifest_item)

        manifest = ExportManifest(
            exported_at=datetime.now(UTC).isoformat(),
            items=manifest_items,
        )
        archive.writestr(MANIFEST_FILENAME, manifest.model_dump_json(indent=2))

    logger.info(
        "Exported mood board zip",
        extra={"board_id": board_id, "item_count": len(manifest_items)},
    )
    return buffer.getvalue()


def _read_zip_manifest(archive: zipfile.ZipFile) -> ExportManifest:
    try:
        raw = archive.read(MANIFEST_FILENAME)
    except KeyError as exc:
        raise BoardImportError("ZIP must contain board-export.json") from exc

    try:
        data = json.loads(raw.decode("utf-8"))
        return ExportManifest.model_validate(data)
    except (UnicodeDecodeError, json.JSONDecodeError, ValidationError) as exc:
        raise BoardImportError("Invalid board-export.json manifest") from exc


def _safe_zip_member(name: str) -> bool:
    normalized = name.replace("\\", "/")
    if normalized.startswith("/") or ".." in normalized.split("/"):
        return False
    suffix = "." + normalized.rsplit(".", 1)[-1].lower() if "." in normalized else ""
    if suffix and suffix not in ALLOWED_ZIP_IMAGE_SUFFIXES:
        return False
    return True


def _read_image_from_zip(archive: zipfile.ZipFile, member_name: str) -> bytes | None:
    if not _safe_zip_member(member_name):
        return None
    try:
        content = archive.read(member_name)
    except KeyError:
        return None
    return content if content else None


def import_board_zip(session: Session, board_id: str, zip_bytes: bytes) -> BoardImportResponse:
    if len(zip_bytes) > MAX_IMPORT_ZIP_BYTES:
        max_mb = MAX_IMPORT_ZIP_BYTES // (1024 * 1024)
        raise BoardImportError(f"ZIP exceeds maximum size of {max_mb} MB")

    if not zip_bytes:
        raise BoardImportError("Empty ZIP file")

    boards_domain.ensure_default_board(session)
    added: list[BoardItemResponse] = []
    skipped = 0

    try:
        archive = zipfile.ZipFile(io.BytesIO(zip_bytes))
    except zipfile.BadZipFile as exc:
        raise BoardImportError("File is not a valid ZIP archive") from exc

    with archive:
        manifest = _read_zip_manifest(archive)

        if manifest.version != MANIFEST_VERSION:
            raise BoardImportError(f"Unsupported manifest version: {manifest.version}")

        for index, entry in enumerate(manifest.items):
            if entry.kind == "image":
                if not entry.image_file:
                    skipped += 1
                    logger.warning(
                        "Skipping image import entry without image_file",
                        extra={"board_id": board_id, "index": index},
                    )
                    continue

                content = _read_image_from_zip(archive, entry.image_file)
                if content is None:
                    skipped += 1
                    continue

                suffix = "." + entry.image_file.rsplit(".", 1)[-1].lower()
                original_name = f"import{suffix}"
                asset_id, _stored = storage.save_upload(content, original_name, None)
                thumbnail_url = storage.find_upload_url_for_asset(asset_id)
                added.append(
                    boards_domain.add_image_item(session, board_id, asset_id, thumbnail_url)
                )
                continue

            if entry.kind == "reel_url":
                if not entry.source_url:
                    skipped += 1
                    continue

                thumbnail_url = entry.thumbnail_url
                if entry.thumbnail_file:
                    thumb_bytes = _read_image_from_zip(archive, entry.thumbnail_file)
                    if thumb_bytes is not None:
                        stored = storage.save_link_thumbnail(thumb_bytes)
                        thumbnail_url = f"/uploads/{stored}"

                added.append(
                    boards_domain.add_reel_item(
                        session,
                        board_id,
                        entry.source_url,
                        thumbnail_url,
                    )
                )
                continue

            skipped += 1

    logger.info(
        "Imported mood board zip",
        extra={"board_id": board_id, "added_count": len(added), "skipped_count": skipped},
    )
    return BoardImportResponse(added=added, skipped=skipped)
