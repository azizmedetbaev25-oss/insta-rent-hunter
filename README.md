# Insta Rent Hunter

Автоматический поиск выгодной аренды жилья по **Instagram Reels** маклеров:
- **Apify** собирает свежие рилсы с нужных аккаунтов.
- **Google Gemini** смотрит видео целиком (оценивает состояние ремонта, слушает голос, читает текст на экране и описание) и ставит оценку соотношения **цена / качество ремонта**.
- **GitHub Actions** запускает проверку **1 раз в день** бесплатно в облаке.
- **GitHub Pages** (`docs/index.html`) даёт мобильный дашборд: смотри подходящие, пограничные и пропущенные варианты с телефона и меняй настройки без серверов.
- **Telegram** (по желанию) — присылает пуш-уведомления о лучших квартирах и сводку дня.

---

## Быстрый старт (за 10 минут, без сервера)

### Шаг 1. Получи 2 обязательных ключа
1. **Apify API Token:** зарегистрируйся на [apify.com](https://apify.com/) -> *Settings -> Integrations -> Personal API token*.
2. **Gemini API Key:** зайди в [Google AI Studio](https://aistudio.google.com/) -> *Get API key -> Create API key*.

*(Опционально — если захочешь пуш-уведомления в Telegram)*:
- Создай бота у `@BotFather` -> получи `TELEGRAM_BOT_TOKEN`.
- Узнай свой `TELEGRAM_CHAT_ID` через `@userinfobot`.

### Шаг 2. Залей проект на GitHub
1. Создай новый репозиторий на [github.com](https://github.com/new), например `insta-rent-hunter` (можно **Private**, чтобы твой список маклеров не был публичным — но учти, что бесплатный GitHub Pages работает только для **Public** репозиториев, если у тебя бесплатный аккаунт GitHub).
2. Загрузи файлы из этой папки в репозиторий.

### Шаг 3. Добавь секретные ключи в GitHub
В своём репозитории открой: **Settings -> Secrets and variables -> Actions -> New repository secret**:
- `APIFY_API_TOKEN` — токен Apify
- `GEMINI_API_KEY` — ключ Gemini
- *(опционально)* `TELEGRAM_BOT_TOKEN`
- *(опционально)* `TELEGRAM_CHAT_ID`

### Шаг 4. Включи мобильный дашборд (GitHub Pages)
1. В репозитории открой **Settings -> Pages**.
2. В разделе **Build and deployment** выбери:
   - Source: **Deploy from a branch**
   - Branch: **`main`** -> папка **`/docs`** -> **Save**.
3. Через 1–2 минуты твой сайт откроется по ссылке `https://<твой-ник>.github.io/insta-rent-hunter/`. Добавь его на главный экран телефона!

### Шаг 5. Подключи управление с телефона (опционально)
Чтобы менять `config.yaml` и нажимать **«Запустить проверку»** прямо с телефона внутри дашборда:
1. На GitHub открой **Settings -> Developer settings -> Personal access tokens -> Fine-grained tokens -> Generate new token**.
2. Выбери только свой репозиторий `insta-rent-hunter` и выдай 2 права:
   - **Contents:** Read and write
   - **Actions:** Read and write
3. Открой свой дашборд -> вкладка **«Управление»** -> вставь `owner/repo` и токен -> нажми **«Подключить и загрузить config.yaml»**. Токен хранится только в браузере твоего телефона.

---

## Локальный тестовый запуск (на компьютере)

```bash
pip install -r requirements.txt
cp .env.example .env
# впиши ключи в .env и ники маклеров в config.yaml
python -m src.main --dry-run --limit 2
```

Запуск автотестов:
```bash
pytest -v
```
