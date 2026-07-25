from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.boards import router as boards_router
from app.api.couple import router as couple_router
from app.api.reels import router as reels_router
from app.api.uploads import router as uploads_router
from app.config import ROOT_DIR, settings
from app.schemas import HealthResponse

FRONTEND_DIST = ROOT_DIR / "frontend" / "dist"

app = FastAPI(
    title="Wedding Mood Board API",
    version="0.1.0",
    description="Upload inspiration images and build wedding mood boards.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(uploads_router)
app.include_router(couple_router)
app.include_router(boards_router)
app.include_router(reels_router)


@app.get("/health", response_model=HealthResponse, tags=["system"])
@app.get("/healthcheck", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    return HealthResponse()


# Serve uploaded images from project data/uploads/
settings.upload_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(settings.upload_dir)), name="uploads")

# Serve built Vite frontend when present (production / Render single-service deploy).
if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIST), html=True), name="frontend")
