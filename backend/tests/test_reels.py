import importlib

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import settings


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


def _install_httpx_mock(monkeypatch, *, page_html: str | None, image_bytes: bytes | None) -> None:
    page_url = "https://www.instagram.com/reel/abc123/"
    image_url = "https://cdn.example.com/thumb.jpg"

    class MockResponse:
        def __init__(self, *, text: str = "", content: bytes = b"", url: str = page_url) -> None:
            self.text = text
            self.content = content
            self.url = url
            self.headers = {"content-type": "image/jpeg"}

        def raise_for_status(self) -> None:
            return None

    class MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, url: str, headers=None):
            if page_html is not None and url.rstrip("/") == page_url.rstrip("/"):
                return MockResponse(text=page_html, url=page_url)
            if image_bytes is not None and url == image_url:
                return MockResponse(content=image_bytes, url=image_url)
            raise httpx.HTTPError(f"unexpected url: {url}")

    monkeypatch.setattr(
        "app.services.reel_metadata.httpx.AsyncClient",
        lambda *args, **kwargs: MockClient(),
    )


@pytest.fixture
def mock_httpx(monkeypatch):
    html = (
        "<html><head>"
        '<meta property="og:title" content="Garden Wedding Reel"/>'
        '<meta property="og:image" content="https://cdn.example.com/thumb.jpg"/>'
        "</head></html>"
    )
    _install_httpx_mock(monkeypatch, page_html=html, image_bytes=b"\xff\xd8\xfffake-jpeg")


def test_add_reel_url_fetches_og_and_persists(client: TestClient, mock_httpx, tmp_path) -> None:
    response = client.post(
        "/api/reels/items",
        json={"url": "https://www.instagram.com/reel/abc123/"},
    )
    assert response.status_code == 201
    item = response.json()
    assert item["kind"] == "reel_url"
    assert item["source_url"] == "https://www.instagram.com/reel/abc123/"
    assert item["thumbnail_url"] is not None
    assert item["thumbnail_url"].startswith("/uploads/link-")
    assert item["thumbnail_url"].endswith(".jpg")

    stored_name = item["thumbnail_url"].removeprefix("/uploads/")
    assert (tmp_path / "uploads" / stored_name).is_file()

    board = client.get("/api/boards/default").json()
    assert len(board["items"]) == 1
    assert board["items"][0]["id"] == item["id"]


def test_add_reel_url_root_endpoint(client: TestClient, mock_httpx) -> None:
    response = client.post(
        "/api/reels",
        json={"url": "https://www.pinterest.com/pin/123456/"},
    )
    assert response.status_code == 201
    assert response.json()["source_url"] == "https://www.pinterest.com/pin/123456/"


def test_invalid_url_rejected(client: TestClient) -> None:
    response = client.post("/api/reels/items", json={"url": "not-a-valid-url"})
    assert response.status_code == 422


def test_add_reels_bulk_adds_valid_and_reports_invalid(client: TestClient, mock_httpx) -> None:
    response = client.post(
        "/api/reels/bulk",
        json={
            "urls": [
                "https://www.instagram.com/reel/bulk-one/",
                "not-a-valid-url",
                "https://www.pinterest.com/pin/999/",
            ]
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["added"]) == 2
    assert len(body["failed"]) == 1
    assert body["failed"][0]["url"] == "not-a-valid-url"
    assert "valid" in body["failed"][0]["reason"].lower()

    board = client.get("/api/boards/default").json()
    reel_urls = {item["source_url"] for item in board["items"] if item["kind"] == "reel_url"}
    assert "https://www.instagram.com/reel/bulk-one/" in reel_urls
    assert "https://www.pinterest.com/pin/999/" in reel_urls


def test_add_reels_bulk_rejects_more_than_twenty_urls(client: TestClient) -> None:
    urls = [f"https://www.instagram.com/reel/{index}/" for index in range(21)]
    response = client.post("/api/reels/bulk", json={"urls": urls})
    assert response.status_code == 422


def test_add_reels_bulk_rejects_empty_list(client: TestClient) -> None:
    response = client.post("/api/reels/bulk", json={"urls": []})
    assert response.status_code == 422


def test_add_reel_without_og_generates_fallback_card(client: TestClient, monkeypatch) -> None:
    class FailingClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, _url: str, headers=None):
            raise httpx.HTTPError("blocked")

    monkeypatch.setattr(
        "app.services.reel_metadata.httpx.AsyncClient",
        lambda *args, **kwargs: FailingClient(),
    )

    response = client.post(
        "/api/reels/items",
        json={"url": "https://www.instagram.com/reel/no-og/"},
    )
    assert response.status_code == 201
    item = response.json()
    assert item["source_url"] == "https://www.instagram.com/reel/no-og/"
    assert item["thumbnail_url"] is not None
    assert item["thumbnail_url"].startswith("/uploads/link-")


def test_add_reel_rejects_invalid_og_image_bytes(client: TestClient, monkeypatch, tmp_path) -> None:
    """OG image URLs ending in .jpg often return HTML; must fall back to preview card."""
    page_url = "https://www.instagram.com/reel/blocked-img/"
    image_url = "https://cdninstagram.com/fake-thumb.jpg"
    html = f'<html><head><meta property="og:image" content="{image_url}"/></head></html>'

    class MockResponse:
        def __init__(self, *, text="", content=b"", url=page_url, content_type="text/html") -> None:
            self.text = text
            self.content = content
            self.url = url
            self.headers = {"content-type": content_type}

        def raise_for_status(self) -> None:
            return None

    class MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, url: str, headers=None):
            if url.rstrip("/") == page_url.rstrip("/"):
                return MockResponse(text=html, url=page_url)
            if url == image_url:
                return MockResponse(
                    content=b"<html>login required</html>",
                    url=image_url,
                    content_type="text/html",
                )
            raise httpx.HTTPError(f"unexpected url: {url}")

    monkeypatch.setattr(
        "app.services.reel_metadata.httpx.AsyncClient",
        lambda *args, **kwargs: MockClient(),
    )

    response = client.post("/api/reels/items", json={"url": page_url})
    assert response.status_code == 201
    item = response.json()
    assert item["thumbnail_url"].startswith("/uploads/link-")

    stored_name = item["thumbnail_url"].removeprefix("/uploads/")
    stored_path = tmp_path / "uploads" / stored_name
    assert stored_path.stat().st_size > 100

    from PIL import Image

    with Image.open(stored_path) as img:
        assert img.format == "JPEG"


def test_add_reel_with_twitter_image_only(client: TestClient, monkeypatch, tmp_path) -> None:
    html = (
        "<html><head>"
        '<meta name="twitter:title" content="Pinterest Pin"/>'
        '<meta name="twitter:image" content="https://cdn.example.com/pin.jpg"/>'
        "</head></html>"
    )
    _install_httpx_mock(monkeypatch, page_html=html, image_bytes=b"\xff\xd8\xffpin-image")

    response = client.post(
        "/api/reels/items",
        json={"url": "https://www.instagram.com/reel/abc123/"},
    )
    assert response.status_code == 201
    item = response.json()
    assert item["thumbnail_url"].startswith("/uploads/link-")
    stored_name = item["thumbnail_url"].removeprefix("/uploads/")
    assert (tmp_path / "uploads" / stored_name).stat().st_size > 0


def test_reel_url_survives_startup_sanitize(client: TestClient, mock_httpx, monkeypatch) -> None:
    """Simulate backend restart: sanitize on startup must not drop persisted reel items."""
    monkeypatch.setattr(settings, "seed_example_board", True)

    response = client.post(
        "/api/reels/items",
        json={"url": "https://www.instagram.com/reel/survive-restart/"},
    )
    assert response.status_code == 201
    reel_id = response.json()["id"]

    from app.db.session import get_session_factory
    from app.domain.seed import seed_example_board_if_empty

    session = get_session_factory()()
    try:
        seed_example_board_if_empty(session)
    finally:
        session.close()

    board = client.get("/api/boards/default").json()
    reels = [item for item in board["items"] if item["kind"] == "reel_url"]
    assert len(reels) == 1
    assert reels[0]["id"] == reel_id
    assert reels[0]["source_url"] == "https://www.instagram.com/reel/survive-restart/"


def test_add_facebook_reel_generates_branded_fallback_card(client: TestClient, monkeypatch) -> None:
    """Facebook OG is often blocked; must still persist a local preview card thumbnail."""
    from app.services import reel_metadata

    class FailingClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, _url: str, headers=None):
            raise httpx.HTTPError("blocked")

    monkeypatch.setattr(
        "app.services.reel_metadata.httpx.AsyncClient",
        lambda *args, **kwargs: FailingClient(),
    )

    for fb_url in (
        "https://www.facebook.com/reel/123456789/",
        "https://fb.watch/abc123/",
        "https://fb.com/watch/?v=123",
    ):
        response = client.post("/api/reels/items", json={"url": fb_url})
        assert response.status_code == 201
        item = response.json()
        assert item["source_url"] == fb_url
        assert item["thumbnail_url"] is not None
        assert item["thumbnail_url"].startswith("/uploads/link-")
        assert reel_metadata.is_facebook_url(fb_url)
