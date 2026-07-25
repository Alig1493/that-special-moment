import io
import re
import uuid

import pytest
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient

from app.api.uploads import router
from app.config import settings

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture
def upload_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", tmp_path)
    return tmp_path


@pytest.fixture
def client(upload_dir):
    app = FastAPI()
    app.include_router(router)
    app.mount("/uploads", StaticFiles(directory=str(upload_dir)), name="uploads")
    return TestClient(app)


def test_upload_single_image(client, upload_dir):
    response = client.post(
        "/api/uploads",
        files=[("files", ("garden.png", io.BytesIO(PNG_BYTES), "image/png"))],
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["filename"] == "garden.png"
    assert data[0]["url"].startswith("/uploads/")
    uuid.UUID(data[0]["id"])

    stored_name = data[0]["url"].removeprefix("/uploads/")
    assert (upload_dir / stored_name).exists()
    assert stored_name.startswith(f"{data[0]['id']}.png")


def test_upload_multiple_images(client, upload_dir):
    response = client.post(
        "/api/uploads",
        files=[
            ("files", ("one.png", io.BytesIO(PNG_BYTES), "image/png")),
            ("files", ("two.jpg", io.BytesIO(PNG_BYTES), "image/jpeg")),
        ],
    )

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    filenames = {item["filename"] for item in data}
    assert filenames == {"one.png", "two.jpg"}
    assert all((upload_dir / item["url"].removeprefix("/uploads/")).exists() for item in data)


def test_sanitizes_filename(client):
    response = client.post(
        "/api/uploads",
        files=[("files", ("../../evil name!.png", io.BytesIO(PNG_BYTES), "image/png"))],
    )

    assert response.status_code == 200
    assert response.json()[0]["filename"] == "evil_name_.png"


def test_rejects_non_image(client):
    response = client.post(
        "/api/uploads",
        files=[("files", ("notes.txt", io.BytesIO(b"hello"), "text/plain"))],
    )

    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


def test_rejects_empty_file_list(client):
    response = client.post("/api/uploads", files=[])

    assert response.status_code == 422


def test_stored_name_is_uuid_with_extension(client, upload_dir):
    response = client.post(
        "/api/uploads",
        files=[("files", ("photo.png", io.BytesIO(PNG_BYTES), "image/png"))],
    )

    stored_name = response.json()[0]["url"].removeprefix("/uploads/")
    assert re.fullmatch(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.png",
        stored_name,
    )
