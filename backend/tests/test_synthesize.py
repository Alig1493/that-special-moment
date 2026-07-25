import base64
import importlib

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.config import settings

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
SYNTH_IMAGE_B64 = base64.standard_b64encode(PNG_BYTES).decode("ascii")


def _valid_jpeg_bytes() -> bytes:
    img = Image.new("RGB", (8, 8), color=(120, 80, 40))
    buf = __import__("io").BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


VALID_JPEG = _valid_jpeg_bytes()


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

    importlib.reload(boards_domain)

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client

    session_mod.reset_engine()


def _add_board_image(client: TestClient, asset_id: str, filename: str) -> str:
    (settings.upload_dir / filename).write_bytes(PNG_BYTES)
    response = client.post(
        "/api/boards/default/items",
        json={
            "kind": "image",
            "asset_id": asset_id,
            "thumbnail_url": f"/uploads/{filename}",
        },
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_synthesize_requires_api_key(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "openrouter_api_key", None)
    item_id = _add_board_image(client, "asset-1", "asset-1.jpg")

    response = client.post("/api/boards/default/synthesize", json={"item_ids": [item_id]})

    assert response.status_code == 503
    assert "API key" in response.json()["detail"]


def test_synthesize_requires_item_ids(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")

    response = client.post("/api/boards/default/synthesize", json={})

    assert response.status_code == 422


def test_synthesize_rejects_empty_item_ids(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")

    response = client.post("/api/boards/default/synthesize", json={"item_ids": []})

    assert response.status_code == 422


def test_synthesize_rejects_unknown_item_ids(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")

    response = client.post(
        "/api/boards/default/synthesize",
        json={"item_ids": ["not-on-board"]},
    )

    assert response.status_code == 400
    assert "not on this board" in response.json()["detail"].lower()


def test_synthesize_requires_synthesizable_selection(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")
    reel_response = client.post(
        "/api/boards/default/items",
        json={
            "kind": "reel_url",
            "source_url": "https://instagram.com/reel/abc",
            "thumbnail_url": None,
        },
    )
    assert reel_response.status_code == 201
    reel_id = reel_response.json()["id"]

    response = client.post("/api/boards/default/synthesize", json={"item_ids": [reel_id]})

    assert response.status_code == 400
    assert "no synthesizable images" in response.json()["detail"].lower()


def test_synthesize_returns_image_url(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")
    monkeypatch.setattr(settings, "openrouter_image_model", "google/gemini-2.5-flash-image")

    class MockResponse:
        is_error = False

        def json(self):
            return {"data": [{"b64_json": SYNTH_IMAGE_B64, "media_type": "image/png"}]}

    class MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, headers=None, json=None):
            assert headers is not None
            assert json is not None
            assert url.endswith("/images")
            assert headers["Authorization"] == "Bearer test-key"
            assert json["model"] == "google/gemini-2.5-flash-image"
            assert json["aspect_ratio"] == "1:1"
            assert "prompt" in json
            refs = json["input_references"]
            assert len(refs) <= settings.image_synthesis_max_references
            for ref in refs:
                assert ref["image_url"]["url"].startswith("data:image/jpeg;base64,")
            return MockResponse()

    monkeypatch.setattr(
        "app.services.image_synthesis.httpx.AsyncClient",
        lambda **kwargs: MockClient(),
    )

    item_id_1 = _add_board_image(client, "asset-1", "inspo.jpg")
    _add_board_image(client, "asset-2", "inspo2.jpg")

    response = client.post(
        "/api/boards/default/synthesize",
        json={"item_ids": [item_id_1]},
    )

    assert response.status_code == 200
    data = response.json()
    assert data["image_url"].startswith("/uploads/synthesized-")
    assert data["prompt_used"]

    stored_name = data["image_url"].removeprefix("/uploads/")
    assert (settings.upload_dir / stored_name).exists()


def test_synthesize_limits_references(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")
    monkeypatch.setattr(settings, "image_synthesis_max_references", 2)
    seen_image_count = {"value": 0}

    class MockResponse:
        is_error = False

        def json(self):
            return {"data": [{"b64_json": SYNTH_IMAGE_B64, "media_type": "image/png"}]}

    class MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, headers=None, json=None):
            assert json is not None
            seen_image_count["value"] = len(json["input_references"])
            return MockResponse()

    monkeypatch.setattr(
        "app.services.image_synthesis.httpx.AsyncClient",
        lambda **kwargs: MockClient(),
    )

    item_ids = []
    for idx in range(4):
        item_ids.append(_add_board_image(client, f"asset-{idx}", f"inspo-{idx}.jpg"))

    response = client.post(
        "/api/boards/default/synthesize",
        json={"item_ids": item_ids},
    )

    assert response.status_code == 200
    assert seen_image_count["value"] == 2


def test_synthesize_timeout(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")

    class TimeoutClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, headers=None, json=None):
            import httpx

            raise httpx.TimeoutException("slow model")

    monkeypatch.setattr(
        "app.services.image_synthesis.httpx.AsyncClient",
        lambda **kwargs: TimeoutClient(),
    )

    item_id = _add_board_image(client, "asset-1", "inspo.jpg")

    response = client.post(
        "/api/boards/default/synthesize",
        json={"item_ids": [item_id]},
    )

    assert response.status_code == 504
    assert "timed out" in response.json()["detail"].lower()


def test_synthesize_includes_facebook_link_local_thumbnail(
    client: TestClient, monkeypatch, tmp_path
) -> None:
    """Facebook reel with saved /uploads/link-*.jpg preview must be sent as base64 reference."""
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")
    seen_urls: list[str] = []

    class MockResponse:
        is_error = False

        def json(self):
            return {"data": [{"b64_json": SYNTH_IMAGE_B64, "media_type": "image/png"}]}

    class MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, headers=None, json=None):
            assert json is not None
            for ref in json["input_references"]:
                seen_urls.append(ref["image_url"]["url"])
            return MockResponse()

    monkeypatch.setattr(
        "app.services.image_synthesis.httpx.AsyncClient",
        lambda **kwargs: MockClient(),
    )

    link_name = "link-fb-preview.jpg"
    (settings.upload_dir / link_name).write_bytes(VALID_JPEG)
    reel_response = client.post(
        "/api/boards/default/items",
        json={
            "kind": "reel_url",
            "source_url": "https://www.facebook.com/reel/123456789/",
            "thumbnail_url": f"/uploads/{link_name}",
        },
    )
    assert reel_response.status_code == 201
    reel_id = reel_response.json()["id"]

    response = client.post(
        "/api/boards/default/synthesize",
        json={"item_ids": [reel_id]},
    )

    assert response.status_code == 200
    assert len(seen_urls) == 1
    assert seen_urls[0].startswith("data:image/jpeg;base64,")


def test_synthesize_downloads_facebook_external_thumbnail(client: TestClient, monkeypatch) -> None:
    """External FB CDN thumbnail URLs must be downloaded before OpenRouter call."""
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")
    remote_thumb = "https://scontent.xx.fbcdn.net/v/mock-wedding.jpg"
    seen_urls: list[str] = []

    async def mock_download(url: str, timeout: float = 5.0) -> bytes | None:
        if url == remote_thumb:
            return VALID_JPEG
        return None

    monkeypatch.setattr("app.services.reel_metadata.download_image", mock_download)

    class MockResponse:
        is_error = False

        def json(self):
            return {"data": [{"b64_json": SYNTH_IMAGE_B64, "media_type": "image/png"}]}

    class MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, headers=None, json=None):
            assert json is not None
            for ref in json["input_references"]:
                seen_urls.append(ref["image_url"]["url"])
            return MockResponse()

    monkeypatch.setattr(
        "app.services.image_synthesis.httpx.AsyncClient",
        lambda **kwargs: MockClient(),
    )

    reel_response = client.post(
        "/api/boards/default/items",
        json={
            "kind": "reel_url",
            "source_url": "https://fb.watch/abc123/",
            "thumbnail_url": remote_thumb,
        },
    )
    assert reel_response.status_code == 201
    reel_id = reel_response.json()["id"]

    response = client.post(
        "/api/boards/default/synthesize",
        json={"item_ids": [reel_id]},
    )

    assert response.status_code == 200
    assert len(seen_urls) == 1
    assert seen_urls[0].startswith("data:image/jpeg;base64,")
    assert not seen_urls[0].startswith("https://")


def test_synthesize_includes_couple_headshots(client: TestClient, monkeypatch) -> None:
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")
    monkeypatch.setattr(
        settings,
        "openrouter_subject_image_model",
        "google/gemini-3-pro-image",
    )
    seen_payload = {"value": {}}
    seen_image_count = {"value": 0}

    class MockResponse:
        is_error = False

        def json(self):
            return {"data": [{"b64_json": SYNTH_IMAGE_B64, "media_type": "image/png"}]}

    class MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, headers=None, json=None):
            assert json is not None
            seen_payload["value"] = json
            seen_image_count["value"] = len(json["input_references"])
            return MockResponse()

    monkeypatch.setattr(
        "app.services.image_synthesis.httpx.AsyncClient",
        lambda **kwargs: MockClient(),
    )

    (settings.upload_dir / "couple-bride.jpg").write_bytes(VALID_JPEG)
    (settings.upload_dir / "couple-groom.jpg").write_bytes(VALID_JPEG)
    item_id = _add_board_image(client, "asset-1", "inspo.jpg")

    response = client.post(
        "/api/boards/default/synthesize",
        json={"item_ids": [item_id]},
    )

    assert response.status_code == 200
    payload = seen_payload["value"]
    assert payload["model"] == "google/gemini-3-pro-image"
    assert payload["resolution"] == "2K"
    prompt = payload["prompt"].lower()
    assert "exact same people" in prompt
    assert "bride's portrait" in prompt
    assert "groom's portrait" in prompt
    assert "inspiration" in prompt
    assert seen_image_count["value"] == 3
