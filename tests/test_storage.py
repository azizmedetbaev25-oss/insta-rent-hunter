"""Тесты хранилища просмотренных рилсов (дедупликация)."""

from pathlib import Path

from src.storage import SeenReelsStore


def test_seen_reels_persistence_and_trim(tmp_path: Path) -> None:
    db_path = tmp_path / "seen_reels.json"
    store = SeenReelsStore(path=db_path, max_entries=3)

    store.mark_seen("r1", "2026-01-01T00:00:01+00:00")
    store.mark_seen("r2", "2026-01-01T00:00:02+00:00")
    store.mark_seen("r3", "2026-01-01T00:00:03+00:00")
    store.mark_seen("r4", "2026-01-01T00:00:04+00:00")
    store.save()

    reloaded = SeenReelsStore(path=db_path, max_entries=3)
    assert len(reloaded) == 3
    assert reloaded.has("r1") is False
    assert reloaded.has("r2") is True
    assert reloaded.has("r4") is True
