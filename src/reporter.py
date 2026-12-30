"""Генерация ежедневного текстового отчёта (Markdown) и данных для дашборда (docs/data.json)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from src.analyzer import ListingAnalysis
from src.scraper import ReelItem

SKIP_REASON_LABELS: dict[str, str] = {
    "sale": "Продажа (не аренда)",
    "over_budget": "Дороже бюджета",
    "bad_renovation": "Слабый ремонт",
    "wrong_district": "Не тот район",
    "wrong_rooms": "Не то кол-во комнат",
    "no_price": "Цена не указана",
    "not_housing": "Не жильё / реклама",
    "other": "Другое",
}


@dataclass
class EvaluatedReel:
    """Рилс вместе с результатом анализа и итоговым статусом."""

    reel: ReelItem
    analysis: ListingAnalysis
    status: Literal["matched", "borderline", "skipped"]
    analyzed_at: str


def to_dashboard_record(item: EvaluatedReel) -> dict[str, Any]:
    """Преобразует EvaluatedReel в JSON-запись для docs/data.json."""
    skip_label = (
        SKIP_REASON_LABELS.get(item.analysis.skip_category or "", item.analysis.skip_category)
        if item.status != "matched"
        else None
    )
    return {
        "id": item.reel.reel_id,
        "status": item.status,
        "title": item.analysis.title,
        "url": item.reel.url,
        "thumbnailUrl": item.reel.thumbnail_url,
        "author": f"@{item.reel.owner_username}",
        "publishedAt": item.reel.timestamp,
        "analyzedAt": item.analyzed_at,
        "priceText": item.analysis.price_text or "Цена не указана",
        "price": item.analysis.price_normalized,
        "rooms": item.analysis.rooms,
        "district": item.analysis.district or "Не указан",
        "renovationScore": item.analysis.renovation_score,
        "dealScore": item.analysis.deal_score,
        "renovationNotes": item.analysis.renovation_notes,
        "summary": item.analysis.summary,
        "verdict": item.analysis.why_good_or_bad,
        "skipCategory": item.analysis.skip_category,
        "skipReason": skip_label,
    }


def build_daily_markdown(items: list[EvaluatedReel], date_str: str) -> str:
    """Создаёт подробный текстовый отчёт за день в формате Markdown."""
    matched = [x for x in items if x.status == "matched"]
    borderline = [x for x in items if x.status == "borderline"]
    skipped = [x for x in items if x.status == "skipped"]

    skip_counts: dict[str, int] = {}
    for x in skipped:
        label = SKIP_REASON_LABELS.get(x.analysis.skip_category or "other", "Другое")
        skip_counts[label] = skip_counts.get(label, 0) + 1

    lines: list[str] = [
        f"# Отчёт по аренде за {date_str}",
        "",
        "## Сводка дня",
        f"- **Всего проверено новых рилсов:** {len(items)}",
        f"- **Подходящие:** {len(matched)}",
        f"- **Пограничные (стоит взглянуть):** {len(borderline)}",
        f"- **Пропущено:** {len(skipped)}",
    ]

    if skip_counts:
        lines.append("")
        lines.append("### Причины пропуска")
        for label, count in sorted(skip_counts.items(), key=lambda kv: -kv[1]):
            lines.append(f"- {label}: **{count}**")

    def render_section(title: str, group: list[EvaluatedReel]) -> None:
        lines.extend(["", f"## {title} ({len(group)})", ""])
        if not group:
            lines.append("_Нет вариантов._")
            return
        for idx, item in enumerate(group, start=1):
            a = item.analysis
            r = item.reel
            price = a.price_text or "Цена не указана"
            lines.append(
                f"{idx}. **{a.title}** — `{price}` | Ремонт: **{a.renovation_score}/10** | Выгода: **{a.deal_score}/10** | @{r.owner_username}"
            )
            lines.append(f"   - Ремонт: {a.renovation_notes}")
            lines.append(f"   - Вердикт: {a.why_good_or_bad}")
            lines.append(f"   - Ссылка: {r.url}")

    render_section("Подходящие варианты", matched)
    render_section("Пограничные («на всякий случай посмотри»)", borderline)
    render_section("Пропущенные варианты", skipped)
    lines.append("")

    return "\n".join(lines)


def save_daily_markdown(
    items: list[EvaluatedReel],
    reports_dir: str | Path = "reports",
    date_str: str | None = None,
) -> Path:
    """Сохраняет текстовый отчёт reports/YYYY-MM-DD.md."""
    day = date_str or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out_dir = Path(reports_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{day}.md"
    out_path.write_text(build_daily_markdown(items, day), encoding="utf-8")
    return out_path


def update_dashboard_data(
    new_items: list[EvaluatedReel],
    data_path: str | Path = "docs/data.json",
    max_history: int = 300,
) -> Path:
    """Обновляет docs/data.json для мобильного дашборда на GitHub Pages."""
    path = Path(data_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    existing_items: list[dict[str, Any]] = []
    if path.exists():
        try:
            old = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(old, dict) and isinstance(old.get("items"), list):
                existing_items = old["items"]
        except (json.JSONDecodeError, OSError):
            existing_items = []

    by_id: dict[str, dict[str, Any]] = {
        str(rec["id"]): rec for rec in existing_items if isinstance(rec, dict) and "id" in rec
    }
    for evaluated in new_items:
        rec = to_dashboard_record(evaluated)
        by_id[rec["id"]] = rec

    merged = sorted(
        by_id.values(),
        key=lambda rec: str(rec.get("analyzedAt") or ""),
        reverse=True,
    )[:max_history]

    payload = {
        "updatedAt": datetime.now(timezone.utc).isoformat(),
        "lastRunStats": {
            "checked": len(new_items),
            "matched": sum(1 for x in new_items if x.status == "matched"),
            "borderline": sum(1 for x in new_items if x.status == "borderline"),
            "skipped": sum(1 for x in new_items if x.status == "skipped"),
        },
        "totalStats": {
            "checked": len(merged),
            "matched": sum(1 for x in merged if x.get("status") == "matched"),
            "borderline": sum(1 for x in merged if x.get("status") == "borderline"),
            "skipped": sum(1 for x in merged if x.get("status") == "skipped"),
        },
        "items": merged,
    }

    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path
