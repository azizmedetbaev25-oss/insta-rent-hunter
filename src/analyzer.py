"""Мультимодальный анализ рилсов через Google Gemini API."""

from __future__ import annotations

import time
from typing import Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from src.config import AIConfig, CriteriaConfig
from src.media import PreparedMedia
from src.scraper import ReelItem

SkipCategory = Literal[
    "sale",
    "over_budget",
    "bad_renovation",
    "wrong_district",
    "wrong_rooms",
    "no_price",
    "not_housing",
    "other",
]


class ListingAnalysis(BaseModel):
    """Структурированный результат анализа одного рилса."""

    is_rental: bool = Field(description="True, если это объявление об аренде жилья (не продажа и не реклама).")
    matches_criteria: bool = Field(description="True, если квартира соответствует ключевым параметрам пользователя.")
    is_borderline: bool = Field(
        description="True, если вариант чуть-чуть не прошёл (например, чуть дороже бюджета с торгом или цену не назвали, но ремонт и квартира отличные)."
    )
    renovation_score: int = Field(ge=0, le=10, description="Оценка состояния ремонта по видео от 0 до 10 (0 — если квартиру не показали).")
    deal_score: int = Field(ge=1, le=10, description="Итоговая оценка соотношения цена/качество ремонта от 1 до 10.")
    title: str = Field(description="Короткий понятный заголовок на русском (например: '2-комн. • Центр, новостройка').")
    price_text: str | None = Field(default=None, description="Цена в том виде, как указана в тексте или озвучена в видео.")
    price_normalized: int | None = Field(default=None, description="Числовая цена в целевой валюте пользователя, если можно определить.")
    rooms: int | None = Field(default=None, description="Количество комнат (целое число), если указано.")
    district: str | None = Field(default=None, description="Район, ЖК или ориентир.")
    renovation_notes: str = Field(description="Что видно по состоянию ремонта на видео (мебель, кухня, санузел, свежесть).")
    summary: str = Field(description="Краткая выжимка объявления (2-3 предложения на русском).")
    skip_category: SkipCategory | None = Field(
        default=None,
        description="Категория пропуска, если вариант не подходит. None — если подходит.",
    )
    why_good_or_bad: str = Field(description="Чёткий вердикт: почему это выгодная сделка, пограничный вариант или почему отсеяно.")


def build_prompt(reel: ReelItem, criteria: CriteriaConfig) -> str:
    """Формирует промпт для Gemini с учётом параметров пользователя и сленга маклеров."""
    preferred = ", ".join(criteria.preferred_districts) if criteria.preferred_districts else "любые хорошие районы"
    excluded = ", ".join(criteria.excluded_districts) if criteria.excluded_districts else "нет"
    transcript_block = f"\nАвто-транскрипт из Instagram:\n{reel.transcript}\n" if reel.transcript else ""

    return f"""Ты — опытный эксперт по подбору выгодной аренды жилья.
Проанализируй этот Instagram Reel от маклера @{reel.owner_username}.
Внимательно изучи:
1) Текст описания под видео (caption).
2) Речь в видео (объявления часто на каракалпакском / қарақалпақ тили, узбекском, казахском, русском или в смешанной речи — маклеры часто называют цену и район только голосом).
3) Текст, наложенный поверх видео, И визуальное состояние квартиры на видео (ремонт, мебель, кухня, санузел, свет, свежесть).

Обращай внимание на сленг маклеров и местные термины: например, «2/4/9» означает «2 комнаты, 4 этаж из 9», «евро» — евроремонт, «ориентир» — локация; на каракалпакском/узбекском/казахском: «ижара / ijara / аренда» — аренда, «сатылады / sotiladi» — продажа (НЕ аренда!), «пәтер / үй / kvartira» — квартира/дом, «бөлме / xona» — комнаты. Цены могут быть в сумах (млн сум), долларах ($) или другой валюте — внимательно переводи/сверяй с целевой валютой пользователя.

ПАРАМЕТРЫ ПОЛЬЗОВАТЕЛЯ:
- Город: {criteria.city}
- Тип сделки: {"Аренда" if criteria.deal_type == "rent" else "Покупка"}
- Целевая валюта: {criteria.currency}
- Максимальный бюджет: {criteria.max_price} {criteria.currency}
- Комнаты: от {criteria.min_rooms} до {criteria.max_rooms}
- Желаемые районы: {preferred}
- Исключённые районы: {excluded}
- Минимальная оценка ремонта: {criteria.min_renovation_score}/10
- Минимальная итоговая оценка цена/качество: {criteria.min_deal_score}/10
- Дополнительные пожелания: {criteria.extra_requirements or "нет"}

ПРАВИЛА ОЦЕНКИ:
- Если это продажа квартиры, реклама услуг маклера или не жильё -> is_rental=false, matches_criteria=false, is_borderline=false.
- Оценивай НЕ только цену, а именно СООТНОШЕНИЕ цены к качеству ремонта (deal_score). Дешёвая, но «убитая» квартира должна получить низкий renovation_score и низкий deal_score.
- Ставь is_borderline=true, если квартира не прошла строго по одному критерию (например, дороже бюджета на 10-15%, но ремонт 9-10/10 или есть торг; либо цену не назвали, но по видео квартира отличная) — чтобы пользователь не упустил интересный вариант.
- Все текстовые поля заполняй на русском языке.

ОПИСАНИЕ РИЛСА:
{reel.caption or "(описание пустое)"}
{transcript_block}
"""


def classify_status(analysis: ListingAnalysis, criteria: CriteriaConfig) -> Literal["matched", "borderline", "skipped"]:
    """Единое правило классификации результата для Telegram, Markdown-отчёта и дашборда."""
    if not analysis.is_rental:
        return "skipped"

    price_ok = (
        analysis.price_normalized is None
        or analysis.price_normalized <= criteria.max_price
    )
    score_ok = (
        analysis.deal_score >= criteria.min_deal_score
        and analysis.renovation_score >= criteria.min_renovation_score
    )

    if analysis.matches_criteria and price_ok and score_ok:
        return "matched"
    if analysis.is_borderline:
        return "borderline"
    return "skipped"


class ReelAnalyzer:
    """Обёртка над google-genai для анализа рилсов (текст + видео/аудио)."""

    def __init__(self, api_key: str, ai_config: AIConfig) -> None:
        self.client = genai.Client(api_key=api_key)
        self.model = ai_config.model

    def analyze(
        self,
        reel: ReelItem,
        criteria: CriteriaConfig,
        media: PreparedMedia | None = None,
    ) -> ListingAnalysis:
        prompt = build_prompt(reel, criteria)
        uploaded_file = None
        contents: list[object] = []

        try:
            if media is not None:
                uploaded_file = self.client.files.upload(
                    file=str(media.file_path),
                    config={"mime_type": media.mime_type},
                )
                # Ждём завершения серверной обработки видеофайла в Gemini Files API
                for _ in range(30):
                    state = getattr(uploaded_file, "state", None)
                    state_name = getattr(state, "name", str(state))
                    if state_name in ("ACTIVE", "None", ""):
                        break
                    if state_name == "FAILED":
                        raise RuntimeError("Gemini не смог обработать видеофайл.")
                    time.sleep(2)
                    uploaded_file = self.client.files.get(name=uploaded_file.name)
                contents.append(uploaded_file)

            contents.append(prompt)

            last_error: Exception | None = None
            for attempt in range(3):
                try:
                    response = self.client.models.generate_content(
                        model=self.model,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            response_schema=ListingAnalysis,
                            temperature=0.2,
                        ),
                    )
                    return ListingAnalysis.model_validate_json(response.text)
                except Exception as exc:
                    last_error = exc
                    err_text = str(exc).lower()
                    is_retryable = (
                        "429" in err_text
                        or "503" in err_text
                        or "resource_exhausted" in err_text
                        or "unavailable" in err_text
                        or "quota" in err_text
                    )
                    if is_retryable and attempt < 2:
                        time.sleep(15 * (attempt + 1))
                        continue
                    raise
            assert last_error is not None
            raise last_error
        finally:
            if uploaded_file is not None and getattr(uploaded_file, "name", None):
                try:
                    self.client.files.delete(name=uploaded_file.name)
                except Exception:
                    pass
