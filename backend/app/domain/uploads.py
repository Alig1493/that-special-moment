from fastapi import UploadFile

from app.schemas import UploadResponse
from app.services import openrouter, storage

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


async def upload_images(files: list[UploadFile]) -> list[UploadResponse]:
    results: list[UploadResponse] = []
    for file in files:
        if file.content_type not in ALLOWED_CONTENT_TYPES:
            msg = f"Unsupported file type: {file.content_type or 'unknown'}"
            raise ValueError(msg)

        content = await file.read()
        if not content:
            raise ValueError(f"Empty file: {file.filename or 'upload'}")

        original_filename = storage.sanitize_filename(file.filename or "upload")
        asset_id, stored_filename = storage.save_upload(
            content, original_filename, file.content_type
        )
        tags = await openrouter.extract_vibe_tags(content, file.content_type or "image/jpeg")
        upload = UploadResponse(
            id=asset_id,
            filename=original_filename,
            url=f"/uploads/{stored_filename}",
            tags=tags,
        )
        results.append(upload)
        _try_add_to_default_board(upload)
    return results


def _try_add_to_default_board(upload: UploadResponse) -> None:
    try:
        from app.domain import boards
    except ImportError:
        return

    add_fn = getattr(boards, "add_image_to_default_board", None)
    if callable(add_fn):
        add_fn(upload.id, upload.url)
