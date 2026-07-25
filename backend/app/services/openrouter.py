import base64
import json
import logging
import re

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

_VIBE_PROMPT = (
    "Analyze this wedding inspiration photo. Return 3 to 5 short vibe tags "
    '(e.g. "rustic", "garden", "minimalist") as a JSON array of strings only. '
    "No markdown, no explanation."
)

_TAG_JSON_PATTERN = re.compile(r"\[[^\]]+\]")


def _parse_tags(raw: str) -> list[str]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`").removeprefix("json").strip()

    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return [str(tag).strip() for tag in parsed if str(tag).strip()][:5]
    except json.JSONDecodeError:
        pass

    match = _TAG_JSON_PATTERN.search(text)
    if match:
        try:
            parsed = json.loads(match.group())
            if isinstance(parsed, list):
                return [str(tag).strip() for tag in parsed if str(tag).strip()][:5]
        except json.JSONDecodeError:
            pass

    return []


async def extract_vibe_tags(image_bytes: bytes, content_type: str) -> list[str]:
    """Return wedding vibe tags for an image, or [] if disabled or on failure."""
    if not settings.openrouter_api_key:
        return []

    encoded = base64.standard_b64encode(image_bytes).decode("ascii")
    data_url = f"data:{content_type};base64,{encoded}"
    url = f"{settings.openrouter_base_url.rstrip('/')}/chat/completions"

    payload = {
        "model": settings.openrouter_vision_model,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": _VIBE_PROMPT},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
        "max_tokens": 120,
        "temperature": 0.2,
    }

    headers = {
        "Authorization": f"Bearer {settings.openrouter_api_key}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=settings.vibe_tag_timeout_seconds) as client:
            response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            body = response.json()
            content = body["choices"][0]["message"]["content"]
            tags = _parse_tags(str(content))
            logger.info("Extracted vibe tags", extra={"tag_count": len(tags)})
            return tags
    except Exception as exc:
        logger.warning("Vibe tag extraction failed: %s", exc)
        return []
