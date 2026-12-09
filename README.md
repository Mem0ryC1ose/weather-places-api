# Weather Places API

Курсова робота з дисципліни «Мережні інформаційні технології».
Гнатів Остап, група КІСК-12.

API-сервіс «Погода для збережених місць»: користувач зберігає свої міста, отримує для них
поточну погоду, прогноз, історію за період, порівнює кілька міст і веде нотатки до кожного місця.
Дані про погоду беруться із зовнішнього відкритого джерела [Open-Meteo](https://open-meteo.com/)
(не потребує ключа).

- API: https://api.ostap-hnativ.politechlinux.webuniverseua.com
- Документація (Swagger): https://api.ostap-hnativ.politechlinux.webuniverseua.com/docs
- Веб-інтерфейс: https://ostap-hnativ.politechlinux.webuniverseua.com/app/

## Технології

- Python 3.12, FastAPI, uvicorn
- SQLite (модуль `sqlite3` зі стандартної бібліотеки)
- httpx — запити до Open-Meteo
- pytest — тести
- Сервер: Ubuntu 24.04 (Oracle Cloud), systemd, Nginx (reverse proxy, HTTPS від Let's Encrypt)
- Фронтенд: HTML + CSS + JavaScript без фреймворків

## Структура

```
app/
  main.py        — створення застосунку, middleware, підключення роутерів
  config.py      — налаштування зі змінних середовища
  db.py          — SQLite: підключення і створення таблиць
  auth.py        — перевірка X-API-Key (у базі зберігається лише SHA-256 хеш ключа)
  ratelimit.py   — ліміт запитів на ключ (429)
  logging_mw.py  — запис кожного запиту в таблицю request_log
  weather.py     — клієнт Open-Meteo + кеш у SQLite
  version.py     — версія і git-хеш
  routers/       — ендпоінти: service, locations, weather, notes, stats
scripts/create_key.py — створення API-ключа
tests/           — тести (pytest)
frontend/        — веб-інтерфейс
deploy/          — конфіги Nginx, systemd, скрипт оновлення, інструкція SETUP.md
```

## Автентифікація

Усі ендпоінти `/api/v1/*` потребують заголовок `X-API-Key`.
Без ключа або з неправильним ключем — `401 {"detail": "Invalid or missing API key"}`.

Ключ створюється на сервері:

```bash
sudo -u weatherapi DB_PATH=/var/lib/weather-api/app.db .venv/bin/python -m scripts.create_key "Ім'я"
```

Ключ показується лише один раз, у базі зберігається тільки його хеш.

## Ліміт запитів і логування

- Кожен ключ може зробити не більше 30 запитів за хвилину (`RATE_LIMIT_PER_MIN`).
  Понад ліміт — `429 Too Many Requests` із заголовком `Retry-After`.
  У кожній відповіді є `X-RateLimit-Limit` і `X-RateLimit-Remaining`.
- Кожен запит (включно з 401 і 429) записується в таблицю `request_log`:
  час, ключ, метод, шлях, статус, тривалість. Свою статистику можна подивитися через `/api/v1/stats/me`.

## Карта ендпоінтів

Службові (без ключа):

| Метод | Шлях | Опис |
|---|---|---|
| GET | `/health` | перевірка, що сервіс працює |
| GET | `/version` | версія застосунку і хеш git-коміту |
| GET | `/about` | автор сервісу: ім'я та група |
| GET | `/endpoints` | список усіх ендпоінтів |
| GET | `/docs` | Swagger UI |

Основні (з `X-API-Key`):

| # | Метод | Шлях | Опис |
|---|---|---|---|
| 1 | GET | `/api/v1/geocode?q=Львів` | пошук міста за назвою (Open-Meteo Geocoding) |
| 2 | GET | `/api/v1/locations` | список моїх місць |
| 3 | POST | `/api/v1/locations` | додати місце: `{"name": "Львів"}` або з `latitude`/`longitude` |
| 4 | GET | `/api/v1/locations/{id}` | одне місце |
| 5 | PUT | `/api/v1/locations/{id}` | змінити назву, країну, координати |
| 6 | DELETE | `/api/v1/locations/{id}` | видалити місце (разом з нотатками) |
| 7 | GET | `/api/v1/locations/{id}/current` | поточна погода |
| 8 | GET | `/api/v1/locations/{id}/forecast?days=3` | прогноз на 1–16 днів |
| 9 | GET | `/api/v1/locations/{id}/history?start=YYYY-MM-DD&end=YYYY-MM-DD` | погода за минулий період (до 31 дня) |
| 10 | GET | `/api/v1/compare?ids=1,2,3` | поточна погода кількох місць поряд |
| 11 | GET | `/api/v1/locations/{id}/notes` | нотатки до місця |
| 12 | POST | `/api/v1/locations/{id}/notes` | додати нотатку `{"text": "..."}` |
| 13 | PUT | `/api/v1/notes/{id}` | змінити нотатку |
| 14 | DELETE | `/api/v1/notes/{id}` | видалити нотатку |
| 15 | GET | `/api/v1/stats/me` | статистика запитів мого ключа |

Кожен ключ бачить лише свої місця й нотатки: чужий id повертає 404.

## Зовнішнє джерело і кеш

Відповіді Open-Meteo кешуються в SQLite (поточна погода — 10 хв, прогноз — 30 хв,
історія і геокодинг — 24 год). Якщо Open-Meteo недоступний (таймаут 5 с або помилка),
сервіс віддає останні збережені дані з `"stale": true`, а якщо даних немає — `503`.

## Приклади

```bash
API=https://api.ostap-hnativ.politechlinux.webuniverseua.com
KEY=<ваш ключ>

curl $API/version
curl -H "X-API-Key: $KEY" "$API/api/v1/geocode?q=Львів"
curl -X POST -H "X-API-Key: $KEY" -H "Content-Type: application/json" \
     -d '{"name": "Львів"}' $API/api/v1/locations
curl -H "X-API-Key: $KEY" $API/api/v1/locations/1/current
curl -H "X-API-Key: $KEY" "$API/api/v1/locations/1/forecast?days=5"
```

## Локальний запуск і тести

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload
.venv/bin/python -m pytest -q
```

## Розгортання

Перше розгортання описане в [deploy/SETUP.md](deploy/SETUP.md).
Оновлення після `git push`: на сервері `bash /opt/weather-api/deploy/deploy.sh`
(тягне код, оновлює залежності, записує git-хеш і перезапускає сервіс).
