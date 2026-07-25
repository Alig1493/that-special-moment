import base64
import io
import logging
import re
from typing import Any

import httpx
from PIL import Image

from app.config import openrouter_key_config_hint, settings
from app.services import reel_metadata

logger = logging.getLogger(__name__)

_SYNTHESIS_PROMPT = (
    "Synthesize one cohesive wedding scene combining these inspiration elements "
    "into a single photorealistic image of an ideal wedding look. Blend venue, "
    "decor, attire, and mood harmoniously. Elegant, romantic, magazine-quality."
)

_SYNTHESIS_PROMPT_WITH_SUBJECTS = (
    "Create one cohesive, photorealistic wedding scene image. "
    "CRITICAL IDENTITY RULE: The bride and groom MUST be the exact same people "
    "shown in their portrait reference photos — preserve their precise facial "
    "features, face shape, skin tone, eye color, hair style, hair color, facial "
    "hair, and all distinctive physical traits. Do NOT invent generic or different "
    "faces. The bride's facial likeness is the highest priority — she must be "
    "immediately recognizable as the person in her portrait reference. "
    "Place these two people as the central couple in the scene. "
    "Apply venue, decor, attire style, and mood ONLY from the inspiration "
    "reference images — never copy faces from inspiration photos. "
    "Elegant, romantic, magazine-quality photography."
)

_SUBJECT_ROLES = ("bride", "groom")

_SUBJECT_REFERENCE_LABELS = {
    "bride": (
        "Input reference image {index} is the BRIDE's portrait — this is the most "
        "important identity reference in the entire request. The bride in the output "
        "MUST be recognizably the SAME person: exact face shape, eyes, nose, lips, "
        "skin tone, hair color and style. Do NOT substitute a different face, a "
        "generic model, or a face from any inspiration image."
    ),
    "groom": (
        "Input reference image {index} is the GROOM's portrait — preserve this "
        "person's exact face, skin tone, hair style, facial hair, and all "
        "distinctive facial features as the groom in the wedding scene."
    ),
}

_INSPIRATION_REFERENCE_LABEL = (
    "Input reference images {start_index} onward are wedding inspiration only "
    "(venue, decor, attire, mood). Do NOT use faces from those images as the couple."
)

_LOCAL_EXT_MEDIA: dict[str, str] = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".gif": "image/gif",
}

_DATA_URL_PATTERN = re.compile(r"^data:(?P<media>[^;]+);base64,(?P<data>.+)$", re.DOTALL)

# OpenRouter Image API models that accept the normalized resolution tier.
_RESOLUTION_CAPABLE_MODEL_PREFIXES = (
    "google/gemini-3",
    "bytedance-seed/seedream",
    "sourceful/riverflow",
    "krea/krea",
    "x-ai/grok-imagine",
)


class ImageSynthesisError(Exception):
    """Base error for wedding vision synthesis."""


class ImageSynthesisTimeout(ImageSynthesisError):
    """Raised when OpenRouter does not respond within the timeout budget."""


def _bytes_to_data_url(content: bytes, media_type: str = "image/jpeg") -> dict:
    encoded = base64.standard_b64encode(content).decode("ascii")
    data_url = f"data:{media_type};base64,{encoded}"
    return {"type": "image_url", "image_url": {"url": data_url}}


def _local_upload_reference(thumbnail_url: str) -> dict | None:
    filename = thumbnail_url.removeprefix("/uploads/")
    path = settings.upload_dir / filename
    if not path.is_file():
        logger.warning("Missing local upload for synthesis: %s", filename)
        return None
    content = path.read_bytes()
    media_type = _LOCAL_EXT_MEDIA.get(path.suffix.lower(), "image/jpeg")
    return _bytes_to_data_url(content, media_type)


async def _remote_thumbnail_reference(thumbnail_url: str) -> dict | None:
    """Download external thumbnail URLs so synthesis does not depend on provider fetch."""
    image_bytes = await reel_metadata.download_image(thumbnail_url)
    if not image_bytes or not reel_metadata.is_valid_image_bytes(image_bytes):
        logger.warning("Could not download remote thumbnail for synthesis: %s", thumbnail_url)
        return None
    return _bytes_to_data_url(image_bytes)


async def resolve_image_reference(thumbnail_url: str) -> dict | None:
    """Convert a board thumbnail URL to an OpenRouter image reference."""
    if not thumbnail_url:
        return None

    if thumbnail_url.startswith("/uploads/"):
        return _local_upload_reference(thumbnail_url)

    if thumbnail_url.startswith(("http://", "https://")):
        return await _remote_thumbnail_reference(thumbnail_url)

    return None


def _decode_image_bytes(raw: str) -> bytes:
    match = _DATA_URL_PATTERN.match(raw.strip())
    if match:
        return base64.standard_b64decode(match.group("data"))
    return base64.standard_b64decode(raw)


def _downscale_image_bytes(
    content: bytes,
    *,
    max_dim: int,
    quality: int = 85,
) -> bytes:
    """Resize image so the longest side is at most max_dim."""
    with Image.open(io.BytesIO(content)) as img:
        img = img.convert("RGB")
        img.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="JPEG", quality=quality, optimize=True)
        return out.getvalue()


def _compress_reference(
    ref: dict,
    *,
    max_dim: int | None = None,
    quality: int = 85,
) -> dict:
    """Downscale embedded base64 references; keep remote URLs as-is."""
    url = str(ref["image_url"]["url"])
    if url.startswith(("http://", "https://")):
        return ref

    target_dim = max_dim or settings.image_synthesis_max_image_dimension
    try:
        raw = _decode_image_bytes(url)
        compressed = _downscale_image_bytes(raw, max_dim=target_dim, quality=quality)
    except Exception as exc:
        logger.warning("Could not compress reference image, using original: %s", exc)
        return ref

    encoded = base64.standard_b64encode(compressed).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{encoded}"}}


def prepare_references(references: list[dict], *, reserved: int = 0) -> list[dict]:
    """Limit and compress references before sending to OpenRouter.

    The first `reserved` entries (e.g. couple headshots) are always kept at
    higher resolution than mood-board inspiration images.
    """
    max_refs = settings.image_synthesis_max_references
    reserved_count = min(reserved, len(references), max_refs)
    reserved_refs = references[:reserved_count]
    remaining_budget = max_refs - reserved_count
    rest = references[reserved_count : reserved_count + remaining_budget]
    selected = reserved_refs + rest

    if len(references) > len(selected):
        logger.info(
            "Truncated synthesis references",
            extra={
                "requested": len(references),
                "used": len(selected),
                "reserved": reserved_count,
            },
        )

    subject_dim = settings.image_synthesis_subject_max_image_dimension
    inspiration_dim = settings.image_synthesis_max_image_dimension
    prepared: list[dict] = []
    for index, ref in enumerate(selected):
        if index < reserved_count:
            prepared.append(_compress_reference(ref, max_dim=subject_dim, quality=95))
        else:
            prepared.append(_compress_reference(ref, max_dim=inspiration_dim))
    return prepared


def _resolve_subject_roles(
    subject_reference_count: int,
    subject_roles: tuple[str, ...],
) -> tuple[str, ...]:
    if subject_roles:
        return subject_roles
    return _SUBJECT_ROLES[:subject_reference_count]


def build_synthesis_prompt(
    *,
    has_subjects: bool,
    subject_reference_count: int = 0,
    subject_roles: tuple[str, ...] = (),
) -> str:
    """Build prompt text for the OpenRouter Image API (references are ordered separately)."""
    if not has_subjects:
        return _SYNTHESIS_PROMPT

    roles = _resolve_subject_roles(subject_reference_count, subject_roles)
    parts: list[str] = []
    for index, role in enumerate(roles):
        label = _SUBJECT_REFERENCE_LABELS.get(role, "Portrait reference image {index}:")
        parts.append(label.format(index=index + 1))

    inspiration_start = len(roles) + 1
    parts.append(
        _INSPIRATION_REFERENCE_LABEL.format(start_index=inspiration_start),
    )
    parts.append(_SYNTHESIS_PROMPT_WITH_SUBJECTS)
    return " ".join(parts)


def _select_synthesis_model(*, has_subjects: bool) -> str:
    if has_subjects:
        return settings.openrouter_subject_image_model
    return settings.openrouter_image_model


def _model_supports_resolution(model: str) -> bool:
    return any(model.startswith(prefix) for prefix in _RESOLUTION_CAPABLE_MODEL_PREFIXES)


def _extract_image_bytes_from_images_api(body: dict) -> bytes | None:
    for item in body.get("data") or []:
        b64_json = item.get("b64_json")
        if b64_json:
            return base64.standard_b64decode(str(b64_json))
    return None


def _extract_image_bytes_from_chat_api(message: dict) -> bytes | None:
    images = message.get("images") or []
    for image in images:
        url = (image.get("image_url") or {}).get("url")
        if url:
            return _decode_image_bytes(str(url))

    content = message.get("content")
    if isinstance(content, str) and content.startswith("data:image"):
        return _decode_image_bytes(content)

    return None


def _openrouter_error_message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except Exception:
        return f"OpenRouter returned status {response.status_code}"

    error = body.get("error") or {}
    message = str(error.get("message") or body.get("detail") or "").strip()
    metadata = error.get("metadata") or {}
    provider = metadata.get("provider_name")
    if message and provider:
        return f"{message} (provider: {provider})"
    if message:
        return message
    return f"OpenRouter returned status {response.status_code}"


def _build_images_api_payload(
    prompt: str,
    references: list[dict],
    *,
    model: str,
    has_subjects: bool = False,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "input_references": references,
        "aspect_ratio": "1:1",
    }
    if _model_supports_resolution(model):
        payload["resolution"] = "2K" if has_subjects else "1K"
    if model.startswith("google/"):
        payload["provider"] = {
            "only": ["google-ai-studio"],
            "allow_fallbacks": True,
        }
    return payload


def _build_chat_payload(
    prompt: str,
    references: list[dict],
    *,
    model: str,
    subject_reference_count: int = 0,
    subject_roles: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Legacy chat/completions payload — kept for backward compatibility with custom models."""
    roles = _resolve_subject_roles(subject_reference_count, subject_roles)
    content: list[dict] = [{"type": "text", "text": prompt}]
    inspiration_label_added = False

    for index, ref in enumerate(references):
        if index < len(roles):
            role = roles[index]
            label = _SUBJECT_REFERENCE_LABELS.get(role, "Portrait reference:")
            content.append({"type": "text", "text": label.format(index=index + 1)})
        elif not inspiration_label_added:
            content.append(
                {
                    "type": "text",
                    "text": _INSPIRATION_REFERENCE_LABEL.format(
                        start_index=len(roles) + 1,
                    ),
                },
            )
            inspiration_label_added = True

        content.append({"type": "image_url", "image_url": ref["image_url"]})

    return {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "modalities": ["text", "image"],
        "image_config": {
            "aspect_ratio": "1:1",
            "image_size": "1K",
        },
        "provider": {
            "only": ["google-ai-studio"],
            "allow_fallbacks": True,
        },
    }


async def _post_openrouter(
    client: httpx.AsyncClient,
    path: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    url = f"{settings.openrouter_base_url.rstrip('/')}/{path.lstrip('/')}"
    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
    }
    response = await client.post(url, headers=headers, json=payload)
    if response.is_error:
        raise ImageSynthesisError(_openrouter_error_message(response))
    return response.json()


async def generate_synthesized_image(
    references: list[dict],
    *,
    subject_reference_count: int = 0,
    subject_roles: tuple[str, ...] = (),
) -> tuple[bytes, str]:
    """Call OpenRouter to synthesize one wedding vision image from board references."""
    if not settings.openrouter_api_key:
        raise ImageSynthesisError(openrouter_key_config_hint())
    if not references:
        raise ImageSynthesisError("No reference images provided")

    has_subjects = subject_reference_count > 0
    model = _select_synthesis_model(has_subjects=has_subjects)
    roles = _resolve_subject_roles(subject_reference_count, subject_roles)
    prompt = build_synthesis_prompt(
        has_subjects=has_subjects,
        subject_reference_count=subject_reference_count,
        subject_roles=roles,
    )
    refs_for_model = references
    if has_subjects:
        max_total = subject_reference_count + settings.image_synthesis_max_inspiration_with_subjects
        refs_for_model = references[:max_total]
    prepared_refs = prepare_references(
        refs_for_model,
        reserved=subject_reference_count,
    )
    timeout = httpx.Timeout(settings.image_synthesis_timeout_seconds, connect=5.0)
    image_bytes: bytes | None = None
    api_path = "images"

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            body = await _post_openrouter(
                client,
                "images",
                _build_images_api_payload(
                    prompt,
                    prepared_refs,
                    model=model,
                    has_subjects=has_subjects,
                ),
            )
            image_bytes = _extract_image_bytes_from_images_api(body)
    except httpx.TimeoutException as exc:
        raise ImageSynthesisTimeout(
            f"Image synthesis timed out after {settings.image_synthesis_timeout_seconds:.0f}s"
        ) from exc
    except ImageSynthesisError as exc:
        error_text = str(exc).lower()
        if "input_references" not in error_text and "unsupported" not in error_text:
            raise
        logger.info(
            "Image API rejected request; falling back to chat/completions",
            extra={"model": model, "error": str(exc)},
        )
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                body = await _post_openrouter(
                    client,
                    "chat/completions",
                    _build_chat_payload(
                        prompt,
                        prepared_refs,
                        model=model,
                        subject_reference_count=subject_reference_count,
                        subject_roles=roles,
                    ),
                )
                choices = body.get("choices") or []
                message = choices[0].get("message") if choices else {}
                image_bytes = _extract_image_bytes_from_chat_api(message or {})
                api_path = "chat/completions"
        except httpx.TimeoutException as retry_exc:
            raise ImageSynthesisTimeout(
                f"Image synthesis timed out after {settings.image_synthesis_timeout_seconds:.0f}s"
            ) from retry_exc
        except ImageSynthesisError:
            raise exc
        except Exception as retry_exc:
            raise ImageSynthesisError(str(retry_exc)) from retry_exc
    except Exception as exc:
        raise ImageSynthesisError(str(exc)) from exc

    if image_bytes is None:
        raise ImageSynthesisError(
            "No image returned from OpenRouter — verify OPENROUTER_IMAGE_MODEL and "
            "OPENROUTER_SUBJECT_IMAGE_MODEL are valid OpenRouter image models"
        )

    logger.info(
        "Synthesized wedding vision image",
        extra={
            "reference_count": len(prepared_refs),
            "model": model,
            "subject_references": subject_reference_count,
            "subject_roles": list(roles),
            "api": api_path,
        },
    )
    return image_bytes, prompt
