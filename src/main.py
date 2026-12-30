"""Главный оркестратор Insta Rent Hunter."""

from __future__ import annotations

import argparse
import logging
import time
from datetime import datetime, timezone

from src.analyzer import ReelAnalyzer, classify_status
from src.config import load_config, load_secrets
from src.media import prepare_reel_media
from src.notifier import TelegramNotifier
from src.reporter import EvaluatedReel, save_daily_markdown, update_dashboard_data
from src.scraper import fetch_reels
from src.storage import SeenReelsStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("rent_hunter")


def run_pipeline(
    config_path: str = "config.yaml",
    dry_run: bool = False,
    limit: int | None = None,
) -> list[EvaluatedReel]:
    """Запускает полный цикл: Apify -> Gemini -> Отчёт/Дашборд -> (опц.) Telegram."""
    config = load_config(config_path)
    secrets = load_secrets()
    store = SeenReelsStore()

    if not config.apify.usernames:
        logger.warning("В config.yaml не указаны ники маклеров (apify.usernames пустой).")
        return []

    logger.info("Запрашиваю свежие рилсы через Apify для %d аккаунтов...", len(config.apify.usernames))
    all_reels = fetch_reels(secrets.apify_api_token, config.apify)
    new_reels = [r for r in all_reels if not store.has(r.reel_id)]

    if limit is not None:
        new_reels = new_reels[:limit]

    logger.info("Найдено рилсов: %d (новых к анализу: %d)", len(all_reels), len(new_reels))
    if not new_reels:
        return []

    analyzer = ReelAnalyzer(api_key=secrets.gemini_api_key, ai_config=config.ai)
    notifier = (
        TelegramNotifier(secrets.telegram_bot_token, secrets.telegram_chat_id)
        if (secrets.telegram_enabled and config.reporting.send_telegram_notifications and not dry_run)
        else None
    )

    evaluated_items: list[EvaluatedReel] = []
    for idx, reel in enumerate(new_reels, start=1):
        logger.info("[%d/%d] Анализирую @%s (%s)...", idx, len(new_reels), reel.owner_username, reel.reel_id)
        try:
            # В режиме audio_only можно не качать видео, если Instagram уже отдал готовый transcript
            need_media = config.media.mode == "full_video" or not reel.transcript
            video_url = reel.video_url if need_media else None

            with prepare_reel_media(video_url, config.media) as media:
                analysis = analyzer.analyze(reel, config.criteria, media=media)

            status = classify_status(analysis, config.criteria)
            item = EvaluatedReel(
                reel=reel,
                analysis=analysis,
                status=status,
                analyzed_at=datetime.now(timezone.utc).isoformat(),
            )
            evaluated_items.append(item)
            logger.info(
                "  -> Статус: %s | %s | Цена: %s | Ремонт: %d/10 | Выгода: %d/10",
                status,
                analysis.title,
                analysis.price_text or "—",
                analysis.renovation_score,
                analysis.deal_score,
            )

            if status == "matched" and notifier is not None:
                notifier.send_listing(item)

            if not dry_run:
                store.mark_seen(reel.reel_id)
        except Exception as exc:
            logger.error("Ошибка при обработке рилса %s: %s", reel.reel_id, exc)

        if idx < len(new_reels) and config.ai.request_delay_seconds > 0:
            time.sleep(config.ai.request_delay_seconds)

    if not dry_run and evaluated_items:
        store.save()
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        if config.reporting.save_daily_markdown:
            report_path = save_daily_markdown(evaluated_items, date_str=date_str)
            logger.info("Ежедневный отчёт сохранён: %s", report_path)

        if config.reporting.update_dashboard_data:
            data_path = update_dashboard_data(evaluated_items)
            logger.info("Данные дашборда обновлены: %s", data_path)

        if notifier is not None and config.reporting.send_daily_summary_to_telegram:
            notifier.send_daily_summary(evaluated_items, date_str=date_str)
            logger.info("Сводка дня отправлена в Telegram.")
    elif dry_run:
        logger.info("Режим --dry-run: Telegram, seen_reels.json и отчёты не изменялись.")

    return evaluated_items


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Insta Rent Hunter — поиск аренды через Instagram Reels")
    parser.add_argument("--config", default="config.yaml", help="Путь к config.yaml")
    parser.add_argument("--dry-run", action="store_true", help="Тестовый прогон без сохранения и без Telegram")
    parser.add_argument("--limit", type=int, default=None, help="Максимум новых рилсов за этот запуск")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    run_pipeline(config_path=args.config, dry_run=args.dry_run, limit=args.limit)


if __name__ == "__main__":
    main()
