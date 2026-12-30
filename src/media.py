"""Скачивание видео рилсов и (опционально) извлечение аудио через ffmpeg."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import httpx

from src.config import MediaConfig


@dataclass
class PreparedMedia:
    """Путь к временному медиафайлу и его MIME-тип для отправки в Gemini."""

    file_path: Path
    mime_type: str


def _download_file(url: str, dest: Path, max_bytes: int) -> None:
    """Скачивает файл по URL с ограничением размера."""
    with httpx.stream("GET", url, follow_redirects=True, timeout=60.0) as response:
        response.raise_for_status()
        downloaded = 0
        with dest.open("wb") as fh:
            for chunk in response.iter_bytes(chunk_size=65536):
                downloaded += len(chunk)
                if downloaded > max_bytes:
                    raise ValueError(
                        f"Видео превышает лимит размера ({max_bytes // (1024 * 1024)} MB)."
                    )
                fh.write(chunk)


def _extract_audio(video_path: Path, audio_path: Path) -> None:
    """Извлекает лёгкую mp3-дорожку из видео с помощью ffmpeg."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError(
            "ffmpeg не найден в системе. Установи ffmpeg или переключи media.mode на 'full_video'."
        )
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-acodec",
        "libmp3lame",
        "-ab",
        "64k",
        str(audio_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0 or not audio_path.exists():
        raise RuntimeError(f"Ошибка ffmpeg при извлечении аудио: {result.stderr[:300]}")


@contextmanager
def prepare_reel_media(
    video_url: str | None,
    media_config: MediaConfig,
) -> Iterator[PreparedMedia | None]:
    """
    Контекстный менеджер: скачивает видео (или извлекает аудио), отдаёт путь к файлу
    и гарантированно удаляет временные файлы при выходе.
    """
    if not video_url:
        yield None
        return

    max_bytes = media_config.max_video_mb * 1024 * 1024
    with tempfile.TemporaryDirectory(prefix="rent_hunter_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        video_file = tmp_path / "reel.mp4"
        _download_file(video_url, video_file, max_bytes=max_bytes)

        if media_config.mode == "audio_only":
            audio_file = tmp_path / "reel.mp3"
            _extract_audio(video_file, audio_file)
            yield PreparedMedia(file_path=audio_file, mime_type="audio/mpeg")
        else:
            yield PreparedMedia(file_path=video_file, mime_type="video/mp4")
