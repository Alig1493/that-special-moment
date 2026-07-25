from app.services.reel_metadata import is_valid_image_bytes, parse_open_graph


def test_is_valid_image_bytes_rejects_html() -> None:
    assert is_valid_image_bytes(b"<html>login required</html>") is False


def test_is_valid_image_bytes_accepts_jpeg() -> None:
    assert is_valid_image_bytes(b"\xff\xd8\xff\xd9") is False  # too small
    assert is_valid_image_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 20) is False


def test_parse_open_graph_og_and_twitter() -> None:
    html = """
    <html><head>
      <meta property="og:title" content="Garden Wedding"/>
      <meta name="twitter:image" content="/images/preview.jpg"/>
    </head></html>
    """
    meta = parse_open_graph(html, "https://example.com/post/1")
    assert meta.title == "Garden Wedding"
    assert meta.image == "https://example.com/images/preview.jpg"


def test_parse_open_graph_json_ld() -> None:
    html = """
    <html><head>
      <script type="application/ld+json">
      {"@type":"VideoObject","name":"Beach Ceremony","thumbnailUrl":"https://cdn.test/beach.jpg"}
      </script>
    </head></html>
    """
    meta = parse_open_graph(html, "https://pinterest.com/pin/1")
    assert meta.title == "Beach Ceremony"
    assert meta.image == "https://cdn.test/beach.jpg"


def test_parse_open_graph_favicon_from_link_tag() -> None:
    html = '<html><head><link rel="icon" href="/assets/favicon.png"/></head></html>'
    meta = parse_open_graph(html, "https://instagram.com/reel/abc")
    assert meta.favicon == "https://instagram.com/assets/favicon.png"
