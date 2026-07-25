import importlib
import io
import json
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.domain.board_export import MANIFEST_FILENAME


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test.db"
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setattr(settings, "seed_example_board", False)
    monkeypatch.setattr(settings, "upload_dir", upload_dir)

    import app.db.session as session_mod

    session_mod.reset_engine()

    import app.domain.boards as boards_domain

    importlib.reload(boards_domain)

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client

    session_mod.reset_engine()


PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _write_upload(upload_dir, asset_id: str, suffix: str = ".jpg") -> str:
    filename = f"{asset_id}{suffix}"
    (upload_dir / filename).write_bytes(PNG_BYTES)
    return f"/uploads/{filename}"


def test_export_empty_board(client: TestClient) -> None:
    response = client.get("/api/boards/default/export")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/zip"

    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        assert MANIFEST_FILENAME in archive.namelist()
        manifest = json.loads(archive.read(MANIFEST_FILENAME))
        assert manifest["version"] == 1
        assert manifest["items"] == []


def test_export_includes_images_and_manifest(client: TestClient, tmp_path) -> None:
    upload_dir = tmp_path / "uploads"
    asset_id = "export-photo-1"
    thumbnail_url = _write_upload(upload_dir, asset_id)

    create = client.post(
        "/api/boards/default/items",
        json={"kind": "image", "asset_id": asset_id, "thumbnail_url": thumbnail_url},
    )
    assert create.status_code == 201

    response = client.get("/api/boards/default/export")
    assert response.status_code == 200

    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        manifest = json.loads(archive.read(MANIFEST_FILENAME))
        assert len(manifest["items"]) == 1
        item = manifest["items"][0]
        assert item["kind"] == "image"
        assert item["image_file"] is not None
        assert item["image_file"] in archive.namelist()
        assert archive.read(item["image_file"]) == PNG_BYTES


def test_export_includes_reel_with_local_thumbnail(client: TestClient, tmp_path) -> None:
    upload_dir = tmp_path / "uploads"
    link_file = upload_dir / "link-preview.jpg"
    link_file.write_bytes(PNG_BYTES)

    client.post(
        "/api/boards/default/items",
        json={
            "kind": "reel_url",
            "source_url": "https://instagram.com/reel/export-test",
            "thumbnail_url": "/uploads/link-preview.jpg",
        },
    )

    response = client.get("/api/boards/default/export")
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        manifest = json.loads(archive.read(MANIFEST_FILENAME))
        assert len(manifest["items"]) == 1
        item = manifest["items"][0]
        assert item["kind"] == "reel_url"
        assert item["source_url"] == "https://instagram.com/reel/export-test"
        assert item["thumbnail_file"] is not None
        assert item["thumbnail_file"] in archive.namelist()


def test_import_adds_items_to_board(client: TestClient) -> None:
    export_response = client.get("/api/boards/default/export")
    assert export_response.status_code == 200

    board_before = client.get("/api/boards/default").json()
    assert board_before["items"] == []

    import_response = client.post(
        "/api/boards/default/import",
        files={"file": ("mood-board.zip", io.BytesIO(export_response.content), "application/zip")},
    )
    assert import_response.status_code == 200
    assert import_response.json()["added"] == []
    assert import_response.json()["skipped"] == 0


def test_export_import_roundtrip(client: TestClient, tmp_path) -> None:
    upload_dir = tmp_path / "uploads"
    asset_id = "roundtrip-photo"
    thumbnail_url = _write_upload(upload_dir, asset_id)

    client.post(
        "/api/boards/default/items",
        json={"kind": "image", "asset_id": asset_id, "thumbnail_url": thumbnail_url},
    )
    client.post(
        "/api/boards/default/items",
        json={
            "kind": "reel_url",
            "source_url": "https://pinterest.com/pin/roundtrip",
            "thumbnail_url": "https://example.com/remote.jpg",
        },
    )

    export_response = client.get("/api/boards/default/export")
    assert export_response.status_code == 200

    client.delete("/api/boards/default/items")
    board_cleared = client.get("/api/boards/default").json()
    assert board_cleared["items"] == []

    import_response = client.post(
        "/api/boards/default/import",
        files={"file": ("mood-board.zip", io.BytesIO(export_response.content), "application/zip")},
    )
    assert import_response.status_code == 200
    data = import_response.json()
    assert len(data["added"]) == 2
    assert data["skipped"] == 0

    board = client.get("/api/boards/default").json()
    assert len(board["items"]) == 2
    kinds = {item["kind"] for item in board["items"]}
    assert kinds == {"image", "reel_url"}


def test_import_merges_with_existing_items(client: TestClient, tmp_path) -> None:
    upload_dir = tmp_path / "uploads"
    asset_id = "merge-photo"
    thumbnail_url = _write_upload(upload_dir, asset_id)

    client.post(
        "/api/boards/default/items",
        json={"kind": "image", "asset_id": asset_id, "thumbnail_url": thumbnail_url},
    )

    export_response = client.get("/api/boards/default/export")

    client.post(
        "/api/boards/default/items",
        json={"kind": "image", "asset_id": "existing", "thumbnail_url": "/uploads/existing.jpg"},
    )

    import_response = client.post(
        "/api/boards/default/import",
        files={"file": ("mood-board.zip", io.BytesIO(export_response.content), "application/zip")},
    )
    assert import_response.status_code == 200
    assert len(import_response.json()["added"]) == 1

    board = client.get("/api/boards/default").json()
    assert len(board["items"]) == 3


def test_import_rejects_invalid_zip(client: TestClient) -> None:
    response = client.post(
        "/api/boards/default/import",
        files={"file": ("bad.zip", io.BytesIO(b"not-a-zip"), "application/zip")},
    )
    assert response.status_code == 400
    assert "valid ZIP" in response.json()["detail"]


def test_import_rejects_missing_manifest(client: TestClient) -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("images/000.jpg", PNG_BYTES)

    response = client.post(
        "/api/boards/default/import",
        files={"file": ("no-manifest.zip", io.BytesIO(buffer.getvalue()), "application/zip")},
    )
    assert response.status_code == 400
    assert "board-export.json" in response.json()["detail"]
