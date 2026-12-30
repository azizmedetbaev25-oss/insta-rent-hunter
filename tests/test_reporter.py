"""Тесты классификации, Markdown-отчёта, docs/data.json и форматирования Telegram."""

import json
from pathlib import Path

from src.analyzer import ListingAnalysis, classify_status
from src.config import CriteriaConfig
from src.notifier import format_daily_summary, format_listing_caption
from src.reporter import EvaluatedReel, save_daily_markdown, update_dashboard_data
from src.scraper import ReelItem


def _sample_reel(reel_id: str = "ABC123") -> ReelItem:
    return ReelItem(
        reel_id=reel_id,
        url=f"https://www.instagram.com/reel/{reel_id}/",
        owner_username="makler_pro",
        caption="2/4/9 евроремонт $550",
        transcript=None,
        video_url="https://cdn.example.com/v.mp4",
        thumbnail_url="https://cdn.example.com/t.jpg",
        timestamp="2026-12-30T08:00:00Z",
    )


def _sample_analysis(**overrides) -> ListingAnalysis:
    base = dict(
        is_rental=True,
        matches_criteria=True,
        is_borderline=False,
        renovation_score=9,
        deal_score=8,
        title="2-комн. • Центр",
        price_text="$550 / мес",
        price_normalized=550,
        rooms=2,
        district="Центр",
        renovation_notes="Свежий светлый ремонт, новая кухня.",
        summary="Отличная двушка в центре.",
        skip_category=None,
        why_good_or_bad="Хорошее соотношение цена/качество.",
    )
    base.update(overrides)
    return ListingAnalysis(**base)


def test_classify_status_rules() -> None:
    criteria = CriteriaConfig(max_price=600, min_deal_score=7, min_renovation_score=6)

    assert classify_status(_sample_analysis(), criteria) == "matched"
    assert classify_status(_sample_analysis(is_rental=False), criteria) == "skipped"
    assert classify_status(_sample_analysis(renovation_score=4, deal_score=4), criteria) == "skipped"
    assert (
        classify_status(
            _sample_analysis(matches_criteria=False, is_borderline=True, price_normalized=650),
            criteria,
        )
        == "borderline"
    )


def test_markdown_and_dashboard_generation(tmp_path: Path) -> None:
    items = [
        EvaluatedReel(
            reel=_sample_reel("MATCH1"),
            analysis=_sample_analysis(),
            status="matched",
            analyzed_at="2026-12-30T09:00:00+00:00",
        ),
        EvaluatedReel(
            reel=_sample_reel("SKIP1"),
            analysis=_sample_analysis(
                is_rental=False,
                matches_criteria=False,
                deal_score=1,
                renovation_score=5,
                title="Продажа 3-комн.",
                skip_category="sale",
                why_good_or_bad="Это продажа, не аренда.",
            ),
            status="skipped",
            analyzed_at="2026-12-30T09:01:00+00:00",
        ),
    ]

    md_path = save_daily_markdown(items, reports_dir=tmp_path / "reports", date_str="2026-12-30")
    md_text = md_path.read_text(encoding="utf-8")
    assert "Отчёт по аренде за 2026-12-30" in md_text
    assert "Подходящие варианты (1)" in md_text
    assert "Продажа (не аренда): **1**" in md_text

    data_path = update_dashboard_data(items, data_path=tmp_path / "docs" / "data.json")
    payload = json.loads(data_path.read_text(encoding="utf-8"))
    assert payload["totalStats"]["matched"] == 1
    assert payload["totalStats"]["skipped"] == 1
    assert len(payload["items"]) == 2

    caption = format_listing_caption(items[0])
    assert "2-комн. • Центр" in caption
    assert "9/10" in caption

    summary = format_daily_summary(items, "2026-12-30")
    assert "Проверено новых рилсов: <b>2</b>" in summary
