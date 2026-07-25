from fastapi import APIRouter, File, HTTPException, UploadFile

from app.domain.uploads import upload_images
from app.schemas import UploadResponse

router = APIRouter(prefix="/api/uploads", tags=["uploads"])


@router.post("", response_model=list[UploadResponse])
async def create_uploads(files: list[UploadFile] = File(...)) -> list[UploadResponse]:
    if not files:
        raise HTTPException(status_code=400, detail="No files provided")

    try:
        return await upload_images(files)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
