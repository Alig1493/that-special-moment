import io
import logging
from urllib.parse import urlparse

from PIL import Image, ImageDraw, ImageFont

from app.services import reel_metadata, storage

logger = logging.getLogger(__name__)

_CARD_WIDTH = 480
_CARD_HEIGHT = 360
_BLUSH = (245, 230, 224)
_CREAM = (252, 248, 245)
_SAGE = (139, 154, 125)
_INK = (55, 50, 48)
_INSTAGRAM_GRADIENT_TOP = (131, 58, 180)
_INSTAGRAM_GRADIENT_BOTTOM = (253, 29, 29)
_INSTAGRAM_ACCENT = (225, 48, 108)
_FACEBOOK_BLUE = (24, 119, 242)
_FACEBOOK_BLUE_DARK = (8, 88, 217)
_FACEBOOK_ACCENT = (24, 119, 242)


def _domain_label(url: str) -> str:
    parsed = urlparse(url)
    host = parsed.netloc or url
    return host.removeprefix("www.")


def _truncate(text: str, max_len: int) -> str:
    cleaned = " ".join(text.split())
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip() + "…"


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
        if bold
        else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _paste_favicon(canvas: Image.Image, favicon_bytes: bytes | None) -> None:
    if not favicon_bytes:
        return
    try:
        with Image.open(io.BytesIO(favicon_bytes)) as favicon:
            favicon = favicon.convert("RGBA")
            favicon.thumbnail((56, 56), Image.Resampling.LANCZOS)
            x = (_CARD_WIDTH - favicon.width) // 2
            canvas.paste(favicon, (x, 72), favicon)
    except Exception:
        logger.debug("Could not render favicon for link preview card")


def _draw_instagram_mark(draw: ImageDraw.ImageDraw, center_x: int, center_y: int) -> None:
    """Simple Instagram-style rounded square + lens icon."""
    size = 56
    left = center_x - size // 2
    top = center_y - size // 2
    draw.rounded_rectangle((left, top, left + size, top + size), radius=14, outline=_INK, width=3)
    lens = 22
    draw.ellipse(
        (
            center_x - lens // 2,
            center_y - lens // 2,
            center_x + lens // 2,
            center_y + lens // 2,
        ),
        outline=_INK,
        width=3,
    )
    dot = 7
    draw.ellipse(
        (left + size - 18, top + 10, left + size - 18 + dot, top + 10 + dot),
        fill=_INK,
    )


def _draw_facebook_mark(draw: ImageDraw.ImageDraw, center_x: int, center_y: int) -> None:
    """Simple Facebook-style rounded square + f mark."""
    size = 56
    left = center_x - size // 2
    top = center_y - size // 2
    draw.rounded_rectangle((left, top, left + size, top + size), radius=14, fill=_FACEBOOK_BLUE)
    font = _load_font(34, bold=True)
    draw.text((center_x, center_y), "f", fill=(255, 255, 255), font=font, anchor="mm")


def render_link_preview_card(
    url: str,
    title: str | None = None,
    favicon_bytes: bytes | None = None,
) -> bytes:
    """Render a wedding-themed link preview card as JPEG bytes."""
    instagram = reel_metadata.is_instagram_url(url)
    facebook = reel_metadata.is_facebook_url(url)
    if instagram:
        domain = "instagram.com"
    elif facebook:
        domain = "facebook.com"
    else:
        domain = _domain_label(url)
    headline = _truncate(
        title or ("Instagram Reel" if instagram else "Facebook Reel" if facebook else domain),
        64,
    )
    if instagram:
        badge = "Instagram Reel"
    elif facebook:
        badge = "Facebook Reel"
    else:
        badge = "Wedding inspiration"

    canvas = Image.new("RGB", (_CARD_WIDTH, _CARD_HEIGHT), _CREAM)
    draw = ImageDraw.Draw(canvas)

    if instagram:
        for y in range(_CARD_HEIGHT):
            ratio = y / max(_CARD_HEIGHT - 1, 1)
            color = tuple(
                int(
                    _INSTAGRAM_GRADIENT_TOP[i] * (1 - ratio) + _INSTAGRAM_GRADIENT_BOTTOM[i] * ratio
                )
                for i in range(3)
            )
            draw.line((0, y, _CARD_WIDTH, y), fill=color)
        draw.rounded_rectangle(
            (24, 24, _CARD_WIDTH - 24, _CARD_HEIGHT - 24), radius=18, fill=(255, 255, 255)
        )
        _draw_instagram_mark(draw, _CARD_WIDTH // 2, 92)
    elif facebook:
        for y in range(_CARD_HEIGHT):
            ratio = y / max(_CARD_HEIGHT - 1, 1)
            color = tuple(
                int(_FACEBOOK_BLUE[i] * (1 - ratio) + _FACEBOOK_BLUE_DARK[i] * ratio)
                for i in range(3)
            )
            draw.line((0, y, _CARD_WIDTH, y), fill=color)
        draw.rounded_rectangle(
            (24, 24, _CARD_WIDTH - 24, _CARD_HEIGHT - 24), radius=18, fill=(255, 255, 255)
        )
        _draw_facebook_mark(draw, _CARD_WIDTH // 2, 92)
    else:
        draw.rectangle((0, 0, _CARD_WIDTH, 8), fill=_SAGE)
        draw.rounded_rectangle(
            (24, 24, _CARD_WIDTH - 24, _CARD_HEIGHT - 24), radius=18, fill=_BLUSH
        )
        _paste_favicon(canvas, favicon_bytes)

    title_font = _load_font(22, bold=True)
    domain_font = _load_font(14)
    badge_font = _load_font(11, bold=True)

    badge_bbox = draw.textbbox((0, 0), badge, font=badge_font)
    badge_w = badge_bbox[2] - badge_bbox[0]
    badge_x = (_CARD_WIDTH - badge_w) // 2
    if instagram:
        badge_color = _INSTAGRAM_ACCENT
    elif facebook:
        badge_color = _FACEBOOK_ACCENT
    else:
        badge_color = _SAGE
    draw.text((badge_x, 28), badge, fill=badge_color, font=badge_font)

    title_y = 150 if (favicon_bytes and not instagram and not facebook) else 132
    draw.multiline_text(
        (_CARD_WIDTH // 2, title_y),
        headline,
        fill=_INK,
        font=title_font,
        anchor="ma",
        spacing=4,
    )
    draw.text(
        (_CARD_WIDTH // 2, _CARD_HEIGHT - 56),
        domain,
        fill=badge_color if (instagram or facebook) else _SAGE,
        font=domain_font,
        anchor="ma",
    )

    out = io.BytesIO()
    canvas.save(out, format="JPEG", quality=88, optimize=True)
    return out.getvalue()


async def resolve_link_thumbnail(url: str) -> str:
    """Fetch OG metadata, download image when possible, else render a preview card."""
    metadata = await reel_metadata.fetch_open_graph(url)

    if metadata.image:
        image_bytes = await reel_metadata.download_image(metadata.image)
        if image_bytes and reel_metadata.is_valid_image_bytes(image_bytes):
            filename = storage.save_link_thumbnail(image_bytes)
            return f"/uploads/{filename}"

    favicon_bytes = None
    skip_favicon = reel_metadata.is_instagram_url(url) or reel_metadata.is_facebook_url(url)
    if metadata.favicon and not skip_favicon:
        favicon_bytes = await reel_metadata.download_image(metadata.favicon, timeout=2.0)

    card_bytes = render_link_preview_card(url, metadata.title, favicon_bytes)
    filename = storage.save_link_thumbnail(card_bytes)
    return f"/uploads/{filename}"
