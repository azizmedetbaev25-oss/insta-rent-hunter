"""Опциональная отправка карточек и ежедневной сводки в Telegram."""

from __future__ import annotations

import html

import httpx

from src.reporter import EvaluatedReel, SKIP_REASON_LABELS


def _esc(text: str | None) -> str:
    return html.escape(text or "")


def format_listing_caption(item: EvaluatedReel) -> str:
    """Форматирует HTML-сообщение для одной подходящей квартиры."""
    a = item.analysis
    r = item.reel
    price = _esc(a.price_text or "Цена не указана")
    district = _esc(a.district or "Не указан")
    rooms = f"{a.rooms}-комн." if a.rooms else "Комнаты не указаны"

    text = (
        f"<b>{_esc(a.title)}</b>\n"
        f"Цена: <b>{price}</b> | {rooms} | {district}\n"
        f"Ремонт: <b>{a.renovation_score}/10</b> | Выгода: <b>{a.deal_score}/10</b>\n\n"
        f"<b>Ремонт по видео:</b> {_esc(a.renovation_notes)}\n"
        f"<b>Вердикт:</b> {_esc(a.why_good_or_bad)}\n\n"
        f"Маклер: @{_esc(r.owner_username)}\n"
        f"<a href=\"{_esc(r.url)}\">Открыть рилс в Instagram</a>"
    )
    # Лимит подписи к фото в Telegram — 1024 символа
    return text[:1000]


def format_daily_summary(items: list[EvaluatedReel], date_str: str) -> str:
    """Форматирует короткий текстовый дайджест дня для Telegram."""
    matched = [x for x in items if x.status == "matched"]
    borderline = [x for x in items if x.status == "borderline"]
    skipped = [x for x in items if x.status == "skipped"]

    lines = [
        f"<b>Аналитика за {date_str}</b>",
        f"Проверено новых рилсов: <b>{len(items)}</b>",
        f"Подходящие: <b>{len(matched)}</b> | Пограничные: <b>{len(borderline)}</b> | Пропущено: <b>{len(skipped)}</b>",
    ]

    if borderline:
        lines.append("\n<b>Пограничные (стоит взглянуть):</b>")
        for x in borderline[:5]:
            price = _esc(x.analysis.price_text or "без цены")
            lines.append(
                f"• <a href=\"{_esc(x.reel.url)}\">{_esc(x.analysis.title)}</a> "
                f"({price}, ремонт {x.analysis.renovation_score}/10) — {_esc(x.analysis.why_good_or_bad)}"
            )

    if skipped:
        counts: dict[str, int] = {}
        for x in skipped:
            label = SKIP_REASON_LABELS.get(x.analysis.skip_category or "other", "Другое")
            counts[label] = counts.get(label, 0) + 1
        reasons_str = ", ".join(f"{k}: {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
        lines.append(f"\n<b>Причины пропуска:</b> {_esc(reasons_str)}")

    return "\n".join(lines)[:4000]


class TelegramNotifier:
    """Простой клиент Telegram Bot API без тяжёлых зависимостей."""

    def __init__(self, bot_token: str, chat_id: str) -> None:
        self.base_url = f"https://api.telegram.org/bot{bot_token}"
        self.chat_id = chat_id

    def send_listing(self, item: EvaluatedReel) -> None:
        caption = format_listing_caption(item)
        with httpx.Client(timeout=30.0) as client:
            if item.reel.thumbnail_url:
                resp = client.post(
                    f"{self.base_url}/sendPhoto",
                    json={
                        "chat_id": self.chat_id,
                        "photo": item.reel.thumbnail_url,
                        "caption": caption,
                        "parse_mode": "HTML",
                    },
                )
                if resp.is_success:
                    return

            resp = client.post(
                f"{self.base_url}/sendMessage",
                json={
                    "chat_id": self.chat_id,
                    "text": caption,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": False,
                },
            )
            resp.raise_for_status()

    def send_daily_summary(self, items: list[EvaluatedReel], date_str: str) -> None:
        text = format_daily_summary(items, date_str)
        with httpx.Client(timeout=30.0) as client:
            resp = client.post(
                f"{self.base_url}/sendMessage",
                json={
                    "chat_id": self.chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                },
            )
            resp.raise_for_status()
