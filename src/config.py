"""Загрузка и валидация config.yaml и переменных окружения."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, field_validator


class ApifyConfig(BaseModel):
    actor_id: str = "deepmine/instagram-reels-search"
    usernames: list[str] = Field(default_factory=list)
    results_limit_per_profile: int = Field(default=5, ge=1, le=50)
    skip_pinned_posts: bool = True
    only_posts_newer_than: str | None = "2 days"

    @field_validator("usernames")
    @classmethod
    def normalize_usernames(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for item in value:
            handle = item.strip().lstrip("@")
            if handle and handle not in cleaned:
                cleaned.append(handle)
        return cleaned


class AIConfig(BaseModel):
    model: str = "gemini-3.5-flash-lite"
    request_delay_seconds: float = Field(default=5.0, ge=0.0, le=60.0)


class MediaConfig(BaseModel):
    mode: Literal["full_video", "audio_only"] = "full_video"
    max_video_mb: int = Field(default=35, ge=1, le=200)


class CriteriaConfig(BaseModel):
    city: str = "УКАЗАТЬ_ГОРОД"
    deal_type: Literal["rent", "buy"] = "rent"
    currency: str = "USD"
    max_price: int = Field(default=600, gt=0)
    min_rooms: int = Field(default=1, ge=1)
    max_rooms: int = Field(default=2, ge=1)
    preferred_districts: list[str] = Field(default_factory=list)
    excluded_districts: list[str] = Field(default_factory=list)
    min_deal_score: int = Field(default=7, ge=1, le=10)
    min_renovation_score: int = Field(default=6, ge=1, le=10)
    extra_requirements: str = ""


class ReportingConfig(BaseModel):
    save_daily_markdown: bool = True
    update_dashboard_data: bool = True
    send_telegram_notifications: bool = True
    send_daily_summary_to_telegram: bool = True


class AppConfig(BaseModel):
    apify: ApifyConfig = Field(default_factory=ApifyConfig)
    ai: AIConfig = Field(default_factory=AIConfig)
    media: MediaConfig = Field(default_factory=MediaConfig)
    criteria: CriteriaConfig = Field(default_factory=CriteriaConfig)
    reporting: ReportingConfig = Field(default_factory=ReportingConfig)


class EnvSecrets(BaseModel):
    apify_api_token: str
    gemini_api_key: str
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None

    @property
    def telegram_enabled(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)


def load_config(config_path: str | Path = "config.yaml") -> AppConfig:
    """Читает config.yaml и возвращает валидированный AppConfig."""
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(
            f"Файл настроек не найден: {path.resolve()}. "
            "Создай config.yaml в корне проекта."
        )
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return AppConfig.model_validate(raw)


def load_secrets(env_file: str | Path | None = ".env") -> EnvSecrets:
    """Загружает секретные ключи из .env и переменных окружения."""
    if env_file and Path(env_file).exists():
        load_dotenv(dotenv_path=env_file, override=False)

    apify_token = os.getenv("APIFY_API_TOKEN", "").strip()
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip() or None
    tg_chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip() or None

    missing: list[str] = []
    if not apify_token:
        missing.append("APIFY_API_TOKEN")
    if not gemini_key:
        missing.append("GEMINI_API_KEY")

    if missing:
        raise ValueError(
            "Не заданы обязательные ключи окружения: "
            + ", ".join(missing)
            + ". Добавь их в .env или в GitHub Secrets."
        )

    return EnvSecrets(
        apify_api_token=apify_token,
        gemini_api_key=gemini_key,
        telegram_bot_token=tg_token,
        telegram_chat_id=tg_chat_id,
    )
