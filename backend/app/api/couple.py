from fastapi import APIRouter, File, HTTPException, UploadFile

from app.domain import couple as couple_domain
from app.schemas import CoupleHeadshotsResponse

router = APIRouter(prefix="/api/couple", tags=["couple"])


@router.get("/headshots", response_model=CoupleHeadshotsResponse)
def get_headshots() -> CoupleHeadshotsResponse:
    data = couple_domain.get_headshots()
    return CoupleHeadshotsResponse(**data)


@router.post("/headshots/{role}", response_model=CoupleHeadshotsResponse)
async def upload_headshot(
    role: str,
    file: UploadFile = File(...),
) -> CoupleHeadshotsResponse:
    if role not in couple_domain.ALLOWED_ROLES:
        raise HTTPException(status_code=400, detail="role must be bride or groom")

    try:
        await couple_domain.save_headshot(role, file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    data = couple_domain.get_headshots()
    return CoupleHeadshotsResponse(**data)


@router.delete("/headshots/{role}", response_model=CoupleHeadshotsResponse)
def delete_headshot(role: str) -> CoupleHeadshotsResponse:
    if role not in couple_domain.ALLOWED_ROLES:
        raise HTTPException(status_code=400, detail="role must be bride or groom")

    couple_domain.delete_headshot(role)
    data = couple_domain.get_headshots()
    return CoupleHeadshotsResponse(**data)
