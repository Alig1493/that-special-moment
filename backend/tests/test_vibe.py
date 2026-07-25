import io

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


def test_extract_tags_without_api_key(monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", None)

    import asyncio

    from app.services import openrouter

    tags = asyncio.run(openrouter.extract_vibe_tags(PNG_BYTES, "image/png"))
    assert tags == []


def test_extract_tags_parses_openrouter_response(monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")

    class MockResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": '["rustic", "garden", "romantic"]',
                        }
                    }
                ]
            }

    class MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, headers=None, json=None):
            assert headers is not None
            assert json is not None
            assert headers["Authorization"] == "Bearer test-key"
            assert json["model"] == settings.openrouter_vision_model
            return MockResponse()

    monkeypatch.setattr("app.services.openrouter.httpx.AsyncClient", lambda **kwargs: MockClient())

    import asyncio

    from app.services import openrouter

    tags = asyncio.run(openrouter.extract_vibe_tags(PNG_BYTES, "image/png"))
    assert tags == ["rustic", "garden", "romantic"]


def test_upload_includes_tags_when_configured(client, monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")

    class MockResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self):
            return {"choices": [{"message": {"content": '["minimalist", "modern"]'}}]}

    class MockClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, headers=None, json=None):
            return MockResponse()

    monkeypatch.setattr("app.services.openrouter.httpx.AsyncClient", lambda **kwargs: MockClient())

    response = client.post(
        "/api/uploads",
        files=[("files", ("venue.png", io.BytesIO(PNG_BYTES), "image/png"))],
    )

    assert response.status_code == 200
    data = response.json()[0]
    assert data["tags"] == ["minimalist", "modern"]


def test_upload_empty_tags_when_openrouter_fails(client, monkeypatch):
    monkeypatch.setattr(settings, "openrouter_api_key", "test-key")

    class FailingClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def post(self, url, headers=None, json=None):
            raise TimeoutError("slow model")

    monkeypatch.setattr(
        "app.services.openrouter.httpx.AsyncClient",
        lambda **kwargs: FailingClient(),
    )

    response = client.post(
        "/api/uploads",
        files=[("files", ("venue.png", io.BytesIO(PNG_BYTES), "image/png"))],
    )

    assert response.status_code == 200
    assert response.json()[0]["tags"] == []
