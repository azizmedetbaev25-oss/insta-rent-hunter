"""Тесты загрузки и валидации config.yaml и секретов."""

from pathlib import Path
import pytest

from src.config import load_config, load_secrets


def test_load_config_normalizes_usernames(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.yaml"
    cfg_file.write_text(
        """
apify:
  usernames:
    - "@makler_one"
    - " makler_two "
    - "@makler_one"
criteria:
  city: "Ташкент"
  max_price: 550
""",
        encoding="utf-8",
    )

    cfg = load_config(cfg_file)
    assert cfg.apify.usernames == ["makler_one", "makler_two"]
    assert cfg.criteria.city == "Ташкент"
    assert cfg.criteria.max_price == 550
    assert cfg.media.mode == "full_video"


def test_load_secrets_optional_telegram(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("APIFY_API_TOKEN", "apify_test")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini_test")
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)

    secrets = load_secrets(env_file=tmp_path / "nonexistent.env")
    assert secrets.apify_api_token == "apify_test"
    assert secrets.gemini_api_key == "gemini_test"
    assert secrets.telegram_enabled is False


def test_load_secrets_missing_required(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("APIFY_API_TOKEN", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(ValueError, match="APIFY_API_TOKEN"):
        load_secrets(env_file=tmp_path / "nonexistent.env")
