import re
import uuid
from pathlib import Path

from app.config import settings

_CONTENT_TYPE_EXT: dict[str, str] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heif",
}


def sanitize_filename(name: str) -> str:
    """Keep basename only and replace unsafe characters."""
    cleaned = Path(name).name
    cleaned = re.sub(r"[^\w.\-]", "_", cleaned).strip("._")
    return cleaned or "upload"


def extension_for(original_filename: str, content_type: str | None) -> str:
    suffix = Path(original_filename).suffix.lower()
    if suffix and len(suffix) <= 10 and re.fullmatch(r"\.[a-z0-9]+", suffix):
        return suffix
    if content_type:
        return _CONTENT_TYPE_EXT.get(content_type, ".bin")
    return ".bin"


def save_upload(
    content: bytes, original_filename: str, content_type: str | None
) -> tuple[str, str]:
    """Persist bytes under a uuid filename. Returns (asset_id, stored_filename)."""
    upload_dir = settings.upload_dir
    upload_dir.mkdir(parents=True, exist_ok=True)

    asset_id = str(uuid.uuid4())
    stored_filename = f"{asset_id}{extension_for(original_filename, content_type)}"
    (upload_dir / stored_filename).write_bytes(content)
    return asset_id, stored_filename


def save_synthesized_image(content: bytes) -> str:
    """Persist synthesized image bytes. Returns stored filename."""
    upload_dir = settings.upload_dir
    upload_dir.mkdir(parents=True, exist_ok=True)

    stored_filename = f"synthesized-{uuid.uuid4()}.jpg"
    (upload_dir / stored_filename).write_bytes(content)
    return stored_filename


def save_link_thumbnail(content: bytes) -> str:
    """Persist a link preview thumbnail. Returns stored filename."""
    upload_dir = settings.upload_dir
    upload_dir.mkdir(parents=True, exist_ok=True)

    stored_filename = f"link-{uuid.uuid4()}.jpg"
    (upload_dir / stored_filename).write_bytes(content)
    return stored_filename


def upload_path_for_url(thumbnail_url: str) -> Path | None:
    if not thumbnail_url.startswith("/uploads/"):
        return None
    return settings.upload_dir / thumbnail_url.removeprefix("/uploads/")


def upload_url_exists(thumbnail_url: str) -> bool:
    path = upload_path_for_url(thumbnail_url)
    if path is None:
        return True
    return path.is_file()


def find_upload_url_for_asset(asset_id: str) -> str | None:
    upload_dir = settings.upload_dir
    if not upload_dir.is_dir():
        return None
    for path in sorted(upload_dir.glob(f"{asset_id}.*")):
        if path.is_file():
            return f"/uploads/{path.name}"
    return None


def delete_upload_for_asset(asset_id: str) -> None:
    """Remove stored upload files for an asset id. No-op if none exist."""
    upload_dir = settings.upload_dir
    if not upload_dir.is_dir():
        return
    for path in upload_dir.glob(f"{asset_id}.*"):
        if path.is_file():
            path.unlink(missing_ok=True)


def delete_upload_for_url(thumbnail_url: str) -> None:
    """Remove a stored upload file referenced by a /uploads/ URL. No-op for remote URLs."""
    path = upload_path_for_url(thumbnail_url)
    if path is not None and path.is_file():
        path.unlink(missing_ok=True)
