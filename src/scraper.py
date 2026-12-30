"""Сбор свежих Reels из Instagram через Apify."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from apify_client import ApifyClient

from src.config import ApifyConfig


@dataclass
class ReelItem:
    """Нормализованная карточка одного Instagram Reel."""

    reel_id: str
    url: str
    owner_username: str
    caption: str
    transcript: str | None
    video_url: str | None
    thumbnail_url: str | None
    timestamp: str | None


def normalize_apify_item(raw: dict[str, Any]) -> ReelItem | None:
    """Превращает сырой JSON-объект от Apify (deepmine или apify/instagram-reel-scraper) в ReelItem."""
    reel_id = str(raw.get("shortCode") or raw.get("reelId") or raw.get("id") or "").strip()
    url = str(raw.get("reelUrl") or raw.get("url") or "").strip()
    if not reel_id and url:
        reel_id = url.rstrip("/").split("/")[-1]
    if not reel_id:
        return None

    if not url:
        url = f"https://www.instagram.com/reel/{reel_id}/"

    owner = (
        str(
            raw.get("authorUsername")
            or raw.get("ownerUsername")
            or raw.get("inputUrl")
            or "unknown"
        )
        .strip()
        .lstrip("@")
    )
    caption = str(raw.get("caption") or "").strip()
    transcript_raw = raw.get("transcript")
    transcript = str(transcript_raw).strip() if transcript_raw else None
    video_url = str(raw.get("videoUrl") or "").strip() or None
    thumbnail_url = (
        str(raw.get("cover") or raw.get("displayUrl") or raw.get("thumbnailUrl") or "").strip()
        or None
    )
    timestamp = str(raw.get("postedAt") or raw.get("timestamp") or "").strip() or None

    return ReelItem(
        reel_id=reel_id,
        url=url,
        owner_username=owner,
        caption=caption,
        transcript=transcript,
        video_url=video_url,
        thumbnail_url=thumbnail_url,
        timestamp=timestamp,
    )


def build_actor_input(config: ApifyConfig) -> dict[str, Any]:
    """Формирует входные параметры под выбранного актора Apify."""
    if config.actor_id.startswith("deepmine/"):
        run_input: dict[str, Any] = {
            "profiles": config.usernames,
            "maxReelsPerProfile": config.results_limit_per_profile,
            "skipPinnedPosts": config.skip_pinned_posts,
            "includeVideoUrl": True,
            "includeTranscript": True,
            "includeDetails": True,
        }
        if config.only_posts_newer_than:
            run_input["onlyPostsNewerThan"] = config.only_posts_newer_than
        return run_input

    run_input = {
        "username": config.usernames,
        "resultsLimit": config.results_limit_per_profile,
        "skipPinnedPosts": config.skip_pinned_posts,
    }
    if config.only_posts_newer_than:
        run_input["onlyPostsNewerThan"] = config.only_posts_newer_than
    return run_input


def fetch_reels(apify_token: str, config: ApifyConfig) -> list[ReelItem]:
    """Запускает актор Apify и возвращает список нормализованных рилсов."""
    if not config.usernames:
        return []

    client = ApifyClient(apify_token)
    run_input = build_actor_input(config)

    run = client.actor(config.actor_id).call(run_input=run_input)
    dataset_id = (
        run.get("defaultDatasetId")
        if isinstance(run, dict)
        else getattr(run, "default_dataset_id", None)
    )
    if not dataset_id:
        return []

    reels: list[ReelItem] = []
    seen_in_batch: set[str] = set()
    for raw in client.dataset(dataset_id).iterate_items():
        item = normalize_apify_item(raw)
        if item and item.reel_id not in seen_in_batch:
            seen_in_batch.add(item.reel_id)
            reels.append(item)
    return reels
