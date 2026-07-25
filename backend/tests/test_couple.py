import importlib

import pytest
from fastapi.testclient import TestClient

from app.config import settings


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setattr(settings, "upload_dir", upload_dir)
    monkeypatch.setattr(settings, "seed_example_board", False)

    import app.db.session as session_mod

    session_mod.reset_engine()

    import app.domain.boards as boards_domain
    import app.domain.couple as couple_domain

    importlib.reload(couple_domain)
    importlib.reload(boards_domain)

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client

    session_mod.reset_engine()


def _jpeg_bytes() -> bytes:
    import io

    from PIL import Image

    img = Image.new("RGB", (8, 8), color=(200, 150, 120))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_get_headshots_empty(client: TestClient) -> None:
    response = client.get("/api/couple/headshots")
    assert response.status_code == 200
    data = response.json()
    assert data["bride_url"] is None
    assert data["groom_url"] is None


def test_upload_bride_and_groom_headshots(client: TestClient) -> None:
    jpeg = _jpeg_bytes()

    bride = client.post(
        "/api/couple/headshots/bride",
        files={"file": ("bride.jpg", jpeg, "image/jpeg")},
    )
    assert bride.status_code == 200
    assert bride.json()["bride_url"].startswith("/uploads/couple-bride")

    groom = client.post(
        "/api/couple/headshots/groom",
        files={"file": ("groom.jpg", jpeg, "image/jpeg")},
    )
    assert groom.status_code == 200
    data = groom.json()
    assert data["bride_url"].startswith("/uploads/couple-bride")
    assert data["groom_url"].startswith("/uploads/couple-groom")


def test_upload_rejects_invalid_role(client: TestClient) -> None:
    response = client.post(
        "/api/couple/headshots/officiant",
        files={"file": ("x.jpg", _jpeg_bytes(), "image/jpeg")},
    )
    assert response.status_code == 400


def test_delete_headshot(client: TestClient) -> None:
    jpeg = _jpeg_bytes()

    upload = client.post(
        "/api/couple/headshots/bride",
        files={"file": ("bride.jpg", jpeg, "image/jpeg")},
    )
    assert upload.status_code == 200
    assert upload.json()["bride_url"] is not None

    delete = client.delete("/api/couple/headshots/bride")
    assert delete.status_code == 200
    data = delete.json()
    assert data["bride_url"] is None
    assert data["groom_url"] is None


def test_delete_rejects_invalid_role(client: TestClient) -> None:
    response = client.delete("/api/couple/headshots/officiant")
    assert response.status_code == 400
