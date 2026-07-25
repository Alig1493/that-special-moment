from fastapi import UploadFile

from app.config import settings
from app.services import storage

ALLOWED_ROLES = frozenset({"bride", "groom"})
ALLOWED_CONTENT_TYPES = frozenset(
    {
        "image/jpeg",
        "image/png",
        "image/gif",
        "image/webp",
        "image/heic",
        "image/heif",
    }
)


def _headshot_filename(role: str) -> str:
    return f"couple-{role}"


def headshot_url(role: str) -> str | None:
    """Return the stored headshot URL for bride or groom, if present."""
    if role not in ALLOWED_ROLES:
        return None
    prefix = _headshot_filename(role)
    upload_dir = settings.upload_dir
    if not upload_dir.is_dir():
        return None
    for path in sorted(upload_dir.glob(f"{prefix}.*")):
        if path.is_file():
            return f"/uploads/{path.name}"
    return None


def get_headshots() -> dict[str, str | None]:
    return {
        "bride_url": headshot_url("bride"),
        "groom_url": headshot_url("groom"),
    }


def delete_headshot(role: str) -> None:
    if role not in ALLOWED_ROLES:
        return
    prefix = _headshot_filename(role)
    upload_dir = settings.upload_dir
    if not upload_dir.is_dir():
        return
    for path in upload_dir.glob(f"{prefix}.*"):
        if path.is_file():
            path.unlink(missing_ok=True)


async def save_headshot(role: str, file: UploadFile) -> str:
    if role not in ALLOWED_ROLES:
        msg = f"Invalid role: {role}"
        raise ValueError(msg)
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        msg = f"Unsupported file type: {file.content_type or 'unknown'}"
        raise ValueError(msg)

    content = await file.read()
    if not content:
        msg = f"Empty file: {file.filename or 'upload'}"
        raise ValueError(msg)

    delete_headshot(role)
    upload_dir = settings.upload_dir
    upload_dir.mkdir(parents=True, exist_ok=True)

    ext = storage.extension_for(file.filename or "upload", file.content_type)
    stored_filename = f"{_headshot_filename(role)}{ext}"
    (upload_dir / stored_filename).write_bytes(content)
    return f"/uploads/{stored_filename}"
