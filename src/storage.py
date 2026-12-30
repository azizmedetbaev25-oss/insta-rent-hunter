"""Хранилище уже просмотренных рилсов (дедупликация)."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path


class SeenReelsStore:
    """Хранит ID обработанных рилсов в JSON-файле, чтобы не проверять их повторно."""

    def __init__(self, path: str | Path = "data/seen_reels.json", max_entries: int = 5000) -> None:
        self.path = Path(path)
        self.max_entries = max_entries
        self._records: dict[str, str] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self._records = {}
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self._records = {str(k): str(v) for k, v in data.items()}
            else:
                self._records = {}
        except (json.JSONDecodeError, OSError):
            self._records = {}

    def has(self, reel_id: str) -> bool:
        return reel_id in self._records

    def mark_seen(self, reel_id: str, timestamp: str | None = None) -> None:
        ts = timestamp or datetime.now(timezone.utc).isoformat()
        self._records[reel_id] = ts
        self._trim()

    def _trim(self) -> None:
        if len(self._records) <= self.max_entries:
            return
        # Сохраняем самые свежие записи по времени добавления
        sorted_items = sorted(self._records.items(), key=lambda pair: pair[1])
        self._records = dict(sorted_items[-self.max_entries :])

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(
            json.dumps(self._records, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    def __len__(self) -> int:
        return len(self._records)
