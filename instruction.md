# Email Scraper + Brevo — инструкция

## Быстрый старт

```bash
pip install -r requirements.txt
copy .env.example .env
# Вставь BREVO_API_KEY в .env
copy config.yaml.example config.yaml
# Заполни brevo.* в config.yaml (template_id, sender, subject)
streamlit run app.py
```

## Ежедневный пайплайн (автоматически)

1. Генерация новых запросов из `ideas.csv` + `config/cities.csv`
2. Скрап до `emails_per_day` новых адресов
3. Batch-импорт в Brevo (список «Контакты ДД.ММ.ГГГГ»)
4. Создание и планирование кампании по `brevo.template_id`
5. Архивация в `config/emails_archive/YYYY-MM-DD.txt`, очистка `emails.txt`

Запуск вручную:

```bash
python pipeline.py
```

Автозапуск через Windows Task Scheduler (от админа):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\setup_scheduler.ps1
```

Задача: **EmailScraperPipeline**, ежедневно в 07:00.

## Файлы

| Файл | Назначение |
|------|------------|
| `.env` | `BREVO_API_KEY` (не в git) |
| `config.yaml` | лимиты, scraper, brevo (не в git) |
| `config/queries.csv` | запросы Google, колонка 2: пусто / done |
| `config/emails.txt` | свежие адреса до загрузки в Brevo |
| `config/history.txt` | все когда-либо найденные (антидубликаты) |
| `config/not_found.csv` | URL без email |
| `logs/pipeline.log` | текстовый лог |
| `logs/pipeline.jsonl` | JSON-лог прогонов |

## Brevo

1. Создай шаблон кампании в Brevo UI
2. Укажи `brevo.template_id` в config.yaml
3. Заполни `sender_email`, `sender_name`, `campaign_subject`, `send_time`

Кампания создаётся на **сегодняшний список** (только свежие контакты).

## UI (Streamlit)

- **Dashboard** — метрики и последний прогон
- **Запуск** — полный пайплайн / только скрап / только Brevo / стоп
- **Запросы** — таблица queries.csv + генерация
- **История** — график по архиву
- **Not found** — URL без email
- **Настройки** — config.yaml (без API-ключа)
- **Лог** — tail pipeline.log

## Безопасность

Если API-ключ когда-либо попадал в git — **ротируй его** в Brevo и обнови `.env`.
