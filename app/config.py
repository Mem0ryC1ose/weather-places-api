"""Налаштування застосунку зі змінних середовища (env).

Значення читаються один раз при старті. Тести можуть змінити атрибути
об'єкта `settings` (наприклад, підставити тимчасову БД або малий ліміт).
"""
import os

DEFAULT_FRONTEND_ORIGIN = "https://ostap-hnativ.politechlinux.webuniverseua.com"


class Settings:
    def __init__(self):
        # Шлях до файлу SQLite. На сервері: /var/lib/weather-api/app.db
        self.db_path = os.getenv("DB_PATH", "app.db")
        # Скільки запитів за 60 секунд дозволено одному ключу
        self.rate_limit_per_min = int(os.getenv("RATE_LIMIT_PER_MIN", "30"))
        # Статична версія застосунку (git-хеш визначається окремо у version.py)
        self.app_version = os.getenv("APP_VERSION", "1.0.0")
        # Звідки браузеру дозволено звертатися до API (CORS), через кому
        origins = os.getenv("CORS_ORIGINS", DEFAULT_FRONTEND_ORIGIN)
        self.cors_origins = [o.strip() for o in origins.split(",") if o.strip()]


settings = Settings()
