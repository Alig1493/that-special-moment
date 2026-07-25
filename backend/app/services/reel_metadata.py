import io
import json
import re
from dataclasses import dataclass
from urllib.parse import quote, urljoin, urlparse

import httpx
from PIL import Image

_META_PATTERNS = (
    re.compile(
        r'<meta[^>]+(?:property|name)=["\'](?P<prop>[^"\']+)["\'][^>]+content=["\'](?P<content>[^"\']+)["\']',
        re.IGNORECASE,
    ),
    re.compile(
        r'<meta[^>]+content=["\'](?P<content>[^"\']+)["\'][^>]+(?:property|name)=["\'](?P<prop>[^"\']+)["\']',
        re.IGNORECASE,
    ),
)

_JSON_LD_PATTERN = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(?P<body>.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)

_LINK_ICON_PATTERN = re.compile(
    r'<link[^>]+rel=["\'](?:shortcut )?icon["\'][^>]+href=["\'](?P<href>[^"\']+)["\']',
    re.IGNORECASE,
)
_LINK_ICON_PATTERN_ALT = re.compile(
    r'<link[^>]+href=["\'](?P<href>[^"\']+)["\'][^>]+rel=["\'](?:shortcut )?icon["\']',
    re.IGNORECASE,
)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
_FETCH_HEADERS = {
    "User-Agent": _USER_AGENT,
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept-Encoding": "gzip, deflate, br",
    "Cache-Control": "no-cache",
}

_IMAGE_META_KEYS = frozenset(
    {
        "og:image",
        "og:image:secure_url",
        "og:image:url",
        "twitter:image",
        "twitter:image:src",
    }
)
_TITLE_META_KEYS = frozenset({"og:title", "twitter:title"})

_INSTAGRAM_HOSTS = frozenset({"instagram.com"})
_FACEBOOK_HOSTS = frozenset({"facebook.com", "fb.com", "fb.watch", "m.facebook.com"})


@dataclass(frozen=True)
class OpenGraphMetadata:
    title: str | None = None
    image: str | None = None
    favicon: str | None = None
    final_url: str | None = None


def _normalize_meta_key(raw: str) -> str:
    return raw.strip().lower()


def _normalized_host(url: str) -> str:
    return urlparse(url).netloc.removeprefix("www.").lower()


def is_instagram_url(url: str) -> bool:
    return _normalized_host(url) in _INSTAGRAM_HOSTS


def is_facebook_url(url: str) -> bool:
    host = _normalized_host(url)
    if host in _FACEBOOK_HOSTS:
        return True
    return host.endswith(".facebook.com")


def is_valid_image_bytes(content: bytes) -> bool:
    """Return True only when bytes decode as a real raster image."""
    if not content or len(content) < 12:
        return False
    try:
        with Image.open(io.BytesIO(content)) as img:
            img.verify()
        with Image.open(io.BytesIO(content)) as img:
            img.load()
        return True
    except Exception:
        return False


def _first_image_from_json_ld(node: object) -> str | None:
    if isinstance(node, dict):
        for key in ("image", "thumbnailUrl", "thumbnail"):
            value = node.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
            if isinstance(value, list):
                for item in value:
                    found = _first_image_from_json_ld(item)
                    if found:
                        return found
            if isinstance(value, dict) and value.get("url"):
                url = value.get("url")
                if isinstance(url, str) and url.strip():
                    return url.strip()
        graph = node.get("@graph")
        if isinstance(graph, list):
            for item in graph:
                found = _first_image_from_json_ld(item)
                if found:
                    return found
    elif isinstance(node, list):
        for item in node:
            found = _first_image_from_json_ld(item)
            if found:
                return found
    return None


def _first_title_from_json_ld(node: object) -> str | None:
    if isinstance(node, dict):
        for key in ("name", "headline", "title"):
            value = node.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        graph = node.get("@graph")
        if isinstance(graph, list):
            for item in graph:
                found = _first_title_from_json_ld(item)
                if found:
                    return found
    elif isinstance(node, list):
        for item in node:
            found = _first_title_from_json_ld(item)
            if found:
                return found
    return None


def _parse_json_ld(html: str) -> tuple[str | None, str | None]:
    title: str | None = None
    image: str | None = None
    for match in _JSON_LD_PATTERN.finditer(html):
        body = match.group("body").strip()
        if not body:
            continue
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            continue
        if title is None:
            title = _first_title_from_json_ld(data)
        if image is None:
            image = _first_image_from_json_ld(data)
        if title and image:
            break
    return title, image


def _parse_link_icon(html: str, base_url: str) -> str | None:
    for pattern in (_LINK_ICON_PATTERN, _LINK_ICON_PATTERN_ALT):
        match = pattern.search(html)
        if match:
            return urljoin(base_url, match.group("href").strip())
    parsed = urlparse(base_url)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}/favicon.ico"
    return None


def parse_open_graph(html: str, base_url: str = "") -> OpenGraphMetadata:
    title: str | None = None
    image: str | None = None
    for pattern in _META_PATTERNS:
        for match in pattern.finditer(html):
            prop = _normalize_meta_key(match.group("prop"))
            content = match.group("content").strip()
            if not content:
                continue
            if prop in _TITLE_META_KEYS and title is None:
                title = content
            elif prop in _IMAGE_META_KEYS and image is None:
                image = content

    json_title, json_image = _parse_json_ld(html)
    if title is None:
        title = json_title
    if image is None:
        image = json_image

    favicon = _parse_link_icon(html, base_url) if base_url else None
    if image and base_url:
        image = urljoin(base_url, image)

    return OpenGraphMetadata(title=title, image=image, favicon=favicon, final_url=base_url or None)


async def fetch_instagram_oembed(url: str) -> OpenGraphMetadata | None:
    """Best-effort Instagram oEmbed lookup (often blocked; safe to ignore failures)."""
    if not is_instagram_url(url):
        return None

    oembed_url = f"https://api.instagram.com/oembed/?url={quote(url, safe='')}"
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=5.0) as client:
            response = await client.get(oembed_url, headers=_FETCH_HEADERS)
            response.raise_for_status()
            if "json" not in response.headers.get("content-type", "").lower():
                return None
            data = response.json()
    except Exception:
        return None

    title = data.get("title") or data.get("author_name")
    image = data.get("thumbnail_url")
    if isinstance(title, str):
        title = title.strip() or None
    else:
        title = None
    if isinstance(image, str):
        image = image.strip() or None
    else:
        image = None

    if not title and not image:
        return None

    return OpenGraphMetadata(title=title, image=image, final_url=url)


async def fetch_open_graph(url: str) -> OpenGraphMetadata:
    if is_instagram_url(url):
        oembed = await fetch_instagram_oembed(url)
        if oembed and oembed.image:
            return oembed

    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=10.0) as client:
            response = await client.get(url, headers=_FETCH_HEADERS)
            response.raise_for_status()
            final_url = str(response.url)
            metadata = parse_open_graph(response.text, final_url)
            if is_instagram_url(url) and not metadata.image:
                oembed = await fetch_instagram_oembed(url)
                if oembed:
                    return OpenGraphMetadata(
                        title=metadata.title or oembed.title,
                        image=oembed.image,
                        favicon=metadata.favicon,
                        final_url=final_url,
                    )
            return metadata
    except Exception:
        parsed = urlparse(url)
        fallback_favicon = None
        if parsed.scheme and parsed.netloc:
            fallback_favicon = f"{parsed.scheme}://{parsed.netloc}/favicon.ico"
        return OpenGraphMetadata(favicon=fallback_favicon, final_url=url)


async def download_image(url: str, timeout: float = 5.0) -> bytes | None:
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=timeout) as client:
            response = await client.get(url, headers=_FETCH_HEADERS)
            response.raise_for_status()
            if is_valid_image_bytes(response.content):
                return response.content
    except Exception:
        return None
    return None
