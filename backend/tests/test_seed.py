import importlib

import pytest
from sqlalchemy import func, select

from app.config import ROOT_DIR, settings
from app.db.models import BoardItem
from app.domain import boards as boards_domain
from app.domain.seed import seed_example_board_if_empty
from app.domain.thumbnails import (
    ensure_example_uploads,
    prune_unrecoverable_image_items,
    repair_board_thumbnails,
    sanitize_default_board,
)

FIXTURES_DIR = ROOT_DIR / "tests" / "fixtures" / "wedding"


@pytest.fixture
def session(tmp_path, monkeypatch):
    db_file = tmp_path / "seed.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file}")
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "seed_example_board", True)

    import app.db.session as session_mod

    session_mod.reset_engine()
    importlib.reload(boards_domain)

    boards_domain.init_db()
    db = session_mod.get_session_factory()()
    yield db
    db.close()
    session_mod.reset_engine()


def test_seed_populates_empty_board_with_examples(session):
    seed_example_board_if_empty(session)

    board = boards_domain.get_default_board(session)
    assert len(board.items) == 4
    assert all(item.kind == "image" for item in board.items)
    assert all(item.thumbnail_url and "example-" in item.thumbnail_url for item in board.items)

    count = session.scalar(select(func.count()).select_from(BoardItem))
    assert count == 4


def test_seed_is_idempotent(session):
    seed_example_board_if_empty(session)
    seed_example_board_if_empty(session)

    board = boards_domain.get_default_board(session)
    assert len(board.items) == 4


def test_ensure_example_uploads_copies_fixtures_when_missing(session):
    ensure_example_uploads()

    for asset_id, fixture_name in (
        ("example-garden-backdrop", "garden-backdrop.jpg"),
        ("example-wedding-cake", "wedding-cake.jpg"),
        ("example-wedding-dress", "wedding-dress.jpg"),
        ("example-table-vibe", "table-vibe.jpg"),
    ):
        assert (settings.upload_dir / f"{asset_id}.jpg").is_file()
        assert (FIXTURES_DIR / fixture_name).is_file()


def test_prune_removes_broken_upload_items(session):
    boards_domain.add_image_item(
        session,
        boards_domain.DEFAULT_BOARD_ID,
        "missing-upload",
        "/uploads/missing-upload.png",
    )

    removed = prune_unrecoverable_image_items(session)

    assert removed == 1
    board = boards_domain.get_default_board(session)
    assert board.items == []


def test_repair_restores_example_thumbnail_from_asset_id(session):
    boards_domain.add_image_item(
        session,
        boards_domain.DEFAULT_BOARD_ID,
        "example-garden-backdrop",
        "/uploads/example-garden-backdrop.jpg",
    )
    broken = settings.upload_dir / "example-garden-backdrop.jpg"
    if broken.exists():
        broken.unlink()

    repair_board_thumbnails(session)

    board = boards_domain.get_default_board(session)
    assert board.items[0].thumbnail_url == "/uploads/example-garden-backdrop.jpg"
    assert broken.is_file()


def test_sanitize_prunes_orphans_and_keeps_examples(session):
    for asset_id, _ in (
        ("example-garden-backdrop", "garden-backdrop.jpg"),
        ("example-wedding-cake", "wedding-cake.jpg"),
        ("example-wedding-dress", "wedding-dress.jpg"),
        ("example-table-vibe", "table-vibe.jpg"),
    ):
        boards_domain.add_image_item(
            session,
            boards_domain.DEFAULT_BOARD_ID,
            asset_id,
            f"/uploads/{asset_id}.jpg",
        )

    for index in range(6):
        boards_domain.add_image_item(
            session,
            boards_domain.DEFAULT_BOARD_ID,
            f"missing-{index}",
            f"/uploads/missing-{index}.png",
        )

    ensure_example_uploads()
    sanitize_default_board(session)

    board = boards_domain.get_default_board(session)
    assert len(board.items) == 4
    assert all(item.thumbnail_url and "example-" in item.thumbnail_url for item in board.items)


def test_sanitize_keeps_reel_urls_when_pruning_orphans(session):
    for asset_id, _ in (
        ("example-garden-backdrop", "garden-backdrop.jpg"),
        ("example-wedding-cake", "wedding-cake.jpg"),
        ("example-wedding-dress", "wedding-dress.jpg"),
        ("example-table-vibe", "table-vibe.jpg"),
    ):
        boards_domain.add_image_item(
            session,
            boards_domain.DEFAULT_BOARD_ID,
            asset_id,
            f"/uploads/{asset_id}.jpg",
        )

    boards_domain.add_reel_item(
        session,
        boards_domain.DEFAULT_BOARD_ID,
        "https://www.instagram.com/reel/persist-me/",
        "/uploads/link-persist.jpg",
    )

    for index in range(6):
        boards_domain.add_image_item(
            session,
            boards_domain.DEFAULT_BOARD_ID,
            f"missing-{index}",
            f"/uploads/missing-{index}.png",
        )

    ensure_example_uploads()
    sanitize_default_board(session)

    board = boards_domain.get_default_board(session)
    reels = [item for item in board.items if item.kind == "reel_url"]
    assert len(reels) == 1
    assert reels[0].source_url == "https://www.instagram.com/reel/persist-me/"
    assert len(board.items) == 5


def test_sanitize_resets_board_when_only_orphans_remain(session):
    boards_domain.add_image_item(
        session,
        boards_domain.DEFAULT_BOARD_ID,
        "orphan",
        "/uploads/orphan.png",
    )

    sanitize_default_board(session)

    board = boards_domain.get_default_board(session)
    assert len(board.items) == 4
    assert (settings.upload_dir / "example-garden-backdrop.jpg").is_file()
