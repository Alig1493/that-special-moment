import base64

from PIL import Image

from app.config import settings
from app.services import image_synthesis

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


def _valid_jpeg_bytes() -> bytes:
    img = Image.new("RGB", (8, 8), color=(120, 80, 40))
    buf = __import__("io").BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


VALID_JPEG = _valid_jpeg_bytes()


def _make_png_reference(size: tuple[int, int]) -> dict:
    img = Image.new("RGB", size, color=(200, 100, 50))
    buf = __import__("io").BytesIO()
    img.save(buf, format="PNG")
    encoded = base64.standard_b64encode(buf.getvalue()).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{encoded}"}}


def test_prepare_references_limits_and_compresses(monkeypatch) -> None:
    monkeypatch.setattr(settings, "image_synthesis_max_references", 2)
    monkeypatch.setattr(settings, "image_synthesis_max_image_dimension", 64)

    refs = [_make_png_reference((800, 600)) for _ in range(4)]
    prepared = image_synthesis.prepare_references(refs)

    assert len(prepared) == 2
    for ref in prepared:
        url = ref["image_url"]["url"]
        assert url.startswith("data:image/jpeg;base64,")
        raw = base64.standard_b64decode(url.split(",", 1)[1])
        with Image.open(__import__("io").BytesIO(raw)) as img:
            assert max(img.size) <= 64


def test_prepare_references_reserves_headshots(monkeypatch) -> None:
    monkeypatch.setattr(settings, "image_synthesis_max_references", 3)
    monkeypatch.setattr(settings, "image_synthesis_max_image_dimension", 64)
    monkeypatch.setattr(settings, "image_synthesis_subject_max_image_dimension", 128)

    refs = [_make_png_reference((800, 600)) for _ in range(5)]
    prepared = image_synthesis.prepare_references(refs, reserved=2)

    assert len(prepared) == 3
    for index, ref in enumerate(prepared):
        url = ref["image_url"]["url"]
        raw = base64.standard_b64decode(url.split(",", 1)[1])
        with Image.open(__import__("io").BytesIO(raw)) as img:
            expected_max = 128 if index < 2 else 64
            assert max(img.size) <= expected_max


def test_build_synthesis_prompt_with_subjects() -> None:
    base = image_synthesis.build_synthesis_prompt(has_subjects=False)
    with_subjects = image_synthesis.build_synthesis_prompt(
        has_subjects=True,
        subject_reference_count=2,
        subject_roles=("bride", "groom"),
    )
    assert "headshot" not in base.lower()
    assert "exact same people" in with_subjects.lower()
    assert "do not invent generic" in with_subjects.lower()
    assert "bride's portrait" in with_subjects.lower()
    assert "groom's portrait" in with_subjects.lower()
    assert "highest priority" in with_subjects.lower()


def test_build_synthesis_prompt_uses_actual_subject_roles() -> None:
    groom_only = image_synthesis.build_synthesis_prompt(
        has_subjects=True,
        subject_reference_count=1,
        subject_roles=("groom",),
    )
    assert "groom's portrait" in groom_only.lower()
    assert "bride's portrait" not in groom_only.lower()


def test_build_images_api_payload() -> None:
    refs = [
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,abc"}},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,def"}},
    ]
    payload = image_synthesis._build_images_api_payload(
        "prompt",
        refs,
        model="google/gemini-3-pro-image",
    )
    assert payload["model"] == "google/gemini-3-pro-image"
    assert payload["prompt"] == "prompt"
    assert payload["input_references"] == refs
    assert payload["aspect_ratio"] == "1:1"
    assert payload["resolution"] == "1K"
    assert payload["provider"]["only"] == ["google-ai-studio"]


def test_build_images_api_payload_subject_uses_2k_resolution() -> None:
    payload = image_synthesis._build_images_api_payload(
        "prompt",
        [],
        model="bytedance-seed/seedream-4.5",
        has_subjects=True,
    )
    assert payload["resolution"] == "2K"


def test_build_images_api_payload_flash_model_omits_resolution() -> None:
    payload = image_synthesis._build_images_api_payload(
        "prompt",
        [],
        model="google/gemini-2.5-flash-image",
    )
    assert "resolution" not in payload


def test_select_synthesis_model_uses_subject_model_when_headshots(monkeypatch) -> None:
    monkeypatch.setattr(settings, "openrouter_image_model", "google/gemini-2.5-flash-image")
    monkeypatch.setattr(settings, "openrouter_subject_image_model", "google/gemini-3-pro-image")
    assert image_synthesis._select_synthesis_model(has_subjects=False) == (
        "google/gemini-2.5-flash-image"
    )
    assert image_synthesis._select_synthesis_model(has_subjects=True) == (
        "google/gemini-3-pro-image"
    )


def test_build_chat_payload_labels_headshots() -> None:
    refs = [
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,abc"}},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,def"}},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,ghi"}},
    ]
    payload = image_synthesis._build_chat_payload(
        "prompt",
        refs,
        model="google/gemini-2.5-flash-image",
        subject_reference_count=2,
        subject_roles=("bride", "groom"),
    )
    content = payload["messages"][0]["content"]
    text_parts = [part["text"] for part in content if part["type"] == "text"]
    assert "prompt" in text_parts[0].lower()
    assert any("bride" in text.lower() for text in text_parts)
    assert any("groom" in text.lower() for text in text_parts)
    assert any("inspiration" in text.lower() for text in text_parts)
    assert len([part for part in content if part["type"] == "image_url"]) == 3


def test_prepare_references_keeps_remote_urls() -> None:
    ref = {"type": "image_url", "image_url": {"url": "https://example.com/photo.jpg"}}
    prepared = image_synthesis.prepare_references([ref])
    assert prepared[0]["image_url"]["url"] == "https://example.com/photo.jpg"


async def test_resolve_image_reference_reads_local_upload(tmp_path, monkeypatch) -> None:
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    monkeypatch.setattr(settings, "upload_dir", upload_dir)
    (upload_dir / "link-fb.jpg").write_bytes(VALID_JPEG)

    ref = await image_synthesis.resolve_image_reference("/uploads/link-fb.jpg")

    assert ref is not None
    assert ref["image_url"]["url"].startswith("data:image/jpeg;base64,")


async def test_resolve_image_reference_downloads_remote_url(monkeypatch) -> None:
    remote_url = "https://cdn.example.com/fb-thumb.jpg"

    async def mock_download(url: str, timeout: float = 5.0) -> bytes | None:
        if url == remote_url:
            return VALID_JPEG
        return None

    monkeypatch.setattr("app.services.reel_metadata.download_image", mock_download)

    ref = await image_synthesis.resolve_image_reference(remote_url)

    assert ref is not None
    assert ref["image_url"]["url"].startswith("data:image/jpeg;base64,")


async def test_resolve_image_reference_skips_unreachable_remote(monkeypatch) -> None:
    async def mock_download(_url: str, timeout: float = 5.0) -> bytes | None:
        return None

    monkeypatch.setattr("app.services.reel_metadata.download_image", mock_download)

    ref = await image_synthesis.resolve_image_reference("https://facebook.com/unreachable.jpg")

    assert ref is None
