import importlib

import pytest
from fastapi.testclient import TestClient

from app.config import settings


@pytest.fixture
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setattr(settings, "seed_example_board", False)

    import app.db.session as session_mod

    session_mod.reset_engine()

    import app.domain.boards as boards_domain

    importlib.reload(boards_domain)

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client

    session_mod.reset_engine()


def test_get_default_board_empty(client: TestClient) -> None:
    response = client.get("/api/boards/default")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == "default"
    assert data["title"] == "My Mood Board"
    assert data["items"] == []


def test_add_image_item_and_persist(client: TestClient) -> None:
    create = client.post(
        "/api/boards/default/items",
        json={
            "kind": "image",
            "asset_id": "asset-1",
            "thumbnail_url": "/uploads/asset-1.jpg",
        },
    )
    assert create.status_code == 201
    item = create.json()
    assert item["kind"] == "image"
    assert item["thumbnail_url"] == "/uploads/asset-1.jpg"
    assert item["source_url"] is None

    board = client.get("/api/boards/default").json()
    assert len(board["items"]) == 1
    assert board["items"][0]["id"] == item["id"]


def test_add_reel_item_and_persist(client: TestClient) -> None:
    create = client.post(
        "/api/boards/default/items",
        json={
            "kind": "reel_url",
            "source_url": "https://instagram.com/reel/abc",
            "thumbnail_url": "https://example.com/og.jpg",
        },
    )
    assert create.status_code == 201
    item = create.json()
    assert item["kind"] == "reel_url"
    assert item["source_url"] == "https://instagram.com/reel/abc"
    assert item["thumbnail_url"] == "https://example.com/og.jpg"

    board = client.get("/api/boards/default").json()
    assert len(board["items"]) == 1
    assert board["items"][0]["source_url"] == "https://instagram.com/reel/abc"


def test_items_survive_refresh(client: TestClient) -> None:
    client.post(
        "/api/boards/default/items",
        json={"kind": "image", "asset_id": "a1", "thumbnail_url": "/uploads/a1.jpg"},
    )
    client.post(
        "/api/boards/default/items",
        json={
            "kind": "reel_url",
            "source_url": "https://pinterest.com/pin/1",
            "thumbnail_url": None,
        },
    )

    first = client.get("/api/boards/default").json()
    second = client.get("/api/boards/default").json()
    assert first == second
    assert len(second["items"]) == 2


def test_add_item_validation(client: TestClient) -> None:
    missing_asset = client.post("/api/boards/default/items", json={"kind": "image"})
    assert missing_asset.status_code == 400

    missing_url = client.post("/api/boards/default/items", json={"kind": "reel_url"})
    assert missing_url.status_code == 400


def test_delete_image_item_removes_from_board_and_upload(
    client: TestClient, tmp_path, monkeypatch
) -> None:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    asset_id = "user-photo-1"
    upload_file = upload_dir / f"{asset_id}.jpg"
    upload_file.write_bytes(b"fake-image")
    monkeypatch.setattr("app.services.storage.settings.upload_dir", upload_dir)

    create = client.post(
        "/api/boards/default/items",
        json={
            "kind": "image",
            "asset_id": asset_id,
            "thumbnail_url": f"/uploads/{asset_id}.jpg",
        },
    )
    assert create.status_code == 201
    item_id = create.json()["id"]

    delete = client.delete(f"/api/boards/default/items/{item_id}")
    assert delete.status_code == 204

    board = client.get("/api/boards/default").json()
    assert board["items"] == []
    assert not upload_file.exists()


def test_delete_example_image_keeps_fixture_file(client: TestClient, tmp_path, monkeypatch) -> None:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    asset_id = "example-wedding-dress"
    upload_file = upload_dir / f"{asset_id}.jpg"
    upload_file.write_bytes(b"fixture")
    monkeypatch.setattr("app.services.storage.settings.upload_dir", upload_dir)

    create = client.post(
        "/api/boards/default/items",
        json={
            "kind": "image",
            "asset_id": asset_id,
            "thumbnail_url": f"/uploads/{asset_id}.jpg",
        },
    )
    item_id = create.json()["id"]

    delete = client.delete(f"/api/boards/default/items/{item_id}")
    assert delete.status_code == 204
    assert upload_file.exists()


def test_delete_reel_item(client: TestClient) -> None:
    create = client.post(
        "/api/boards/default/items",
        json={
            "kind": "reel_url",
            "source_url": "https://instagram.com/reel/delete-me",
            "thumbnail_url": "https://example.com/og.jpg",
        },
    )
    item_id = create.json()["id"]

    delete = client.delete(f"/api/boards/default/items/{item_id}")
    assert delete.status_code == 204

    board = client.get("/api/boards/default").json()
    assert board["items"] == []


def test_delete_missing_item_returns_404(client: TestClient) -> None:
    response = client.delete("/api/boards/default/items/does-not-exist")
    assert response.status_code == 404


def test_clear_board_removes_all_items(client: TestClient) -> None:
    client.post(
        "/api/boards/default/items",
        json={"kind": "image", "asset_id": "a1", "thumbnail_url": "/uploads/a1.jpg"},
    )
    client.post(
        "/api/boards/default/items",
        json={
            "kind": "reel_url",
            "source_url": "https://instagram.com/reel/abc",
            "thumbnail_url": "https://example.com/og.jpg",
        },
    )

    clear = client.delete("/api/boards/default/items")
    assert clear.status_code == 204

    board = client.get("/api/boards/default").json()
    assert board["items"] == []


def test_clear_board_deletes_user_uploads_keeps_examples(
    client: TestClient, tmp_path, monkeypatch
) -> None:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    user_asset = "user-photo-clear"
    user_file = upload_dir / f"{user_asset}.jpg"
    user_file.write_bytes(b"user-upload")
    example_asset = "example-wedding-dress"
    example_file = upload_dir / f"{example_asset}.jpg"
    example_file.write_bytes(b"fixture")
    monkeypatch.setattr("app.services.storage.settings.upload_dir", upload_dir)

    client.post(
        "/api/boards/default/items",
        json={
            "kind": "image",
            "asset_id": user_asset,
            "thumbnail_url": f"/uploads/{user_asset}.jpg",
        },
    )
    client.post(
        "/api/boards/default/items",
        json={
            "kind": "image",
            "asset_id": example_asset,
            "thumbnail_url": f"/uploads/{example_asset}.jpg",
        },
    )

    clear = client.delete("/api/boards/default/items")
    assert clear.status_code == 204

    board = client.get("/api/boards/default").json()
    assert board["items"] == []
    assert not user_file.exists()
    assert example_file.exists()


def test_clear_board_deletes_local_link_thumbnails(
    client: TestClient, tmp_path, monkeypatch
) -> None:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    link_file = upload_dir / "link-preview.jpg"
    link_file.write_bytes(b"link-thumb")
    monkeypatch.setattr("app.services.storage.settings.upload_dir", upload_dir)

    client.post(
        "/api/boards/default/items",
        json={
            "kind": "reel_url",
            "source_url": "https://instagram.com/reel/thumb",
            "thumbnail_url": "/uploads/link-preview.jpg",
        },
    )

    clear = client.delete("/api/boards/default/items")
    assert clear.status_code == 204

    board = client.get("/api/boards/default").json()
    assert board["items"] == []
    assert not link_file.exists()
