"""Створити новий API-ключ.

Використання (з кореня проєкту):
    DB_PATH=/var/lib/weather-api/app.db python -m scripts.create_key "Ostap"

Ключ друкується лише один раз: у БД зберігається тільки його SHA-256 хеш,
тому відновити ключ із бази неможливо.
"""
import sys

from app.auth import create_api_key
from app.config import settings
from app.db import init_db


def main() -> None:
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        print('Usage: python -m scripts.create_key "key name"')
        sys.exit(1)

    name = sys.argv[1].strip()
    init_db()  # раптом це перший запуск і таблиць ще нема
    key = create_api_key(name)
    print(f"DB: {settings.db_path}")
    print(f"New API key for '{name}' (save it now, it will not be shown again):")
    print(key)


if __name__ == "__main__":
    main()
