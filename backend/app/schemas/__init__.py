from pydantic import BaseModel, Field, HttpUrl


class HealthResponse(BaseModel):
    status: str = "ok"


class BoardItemCreate(BaseModel):
    kind: str = Field(description="image or reel_url")
    source_url: str | None = None
    asset_id: str | None = None


class BoardItemResponse(BaseModel):
    id: str
    kind: str
    source_url: str | None = None
    asset_id: str | None = None
    thumbnail_url: str | None = None


class BoardResponse(BaseModel):
    id: str
    title: str
    items: list[BoardItemResponse] = Field(default_factory=list)


class UploadResponse(BaseModel):
    id: str
    filename: str
    url: str
    tags: list[str] = Field(default_factory=list)


class ReelUrlCreate(BaseModel):
    url: HttpUrl


class ReelUrlBulkCreate(BaseModel):
    urls: list[str] = Field(..., min_length=1, max_length=20)


class ReelUrlBulkFailure(BaseModel):
    url: str
    reason: str


class ReelUrlBulkResponse(BaseModel):
    added: list[BoardItemResponse] = Field(default_factory=list)
    failed: list[ReelUrlBulkFailure] = Field(default_factory=list)


class CoupleHeadshotsResponse(BaseModel):
    bride_url: str | None = None
    groom_url: str | None = None


class SynthesizeRequest(BaseModel):
    item_ids: list[str] = Field(..., min_length=1)


class SynthesizeResponse(BaseModel):
    image_url: str
    prompt_used: str | None = None


class BoardImportResponse(BaseModel):
    added: list[BoardItemResponse] = Field(default_factory=list)
    skipped: int = 0
