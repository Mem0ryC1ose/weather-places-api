"""Робота з SQLite: підключення і створення таблиць."""
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from app.config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS api_keys (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    name       TEXT NOT NULL,
    key_hash   TEXT NOT NULL UNIQUE,      -- зберігаємо лише SHA-256, не сам ключ
    created_at TEXT NOT NULL,
    is_active  INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS locations (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    key_id     INTEGER NOT NULL REFERENCES api_keys(id),
    name       TEXT NOT NULL,
    country    TEXT,
    latitude   REAL NOT NULL,
    longitude  REAL NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    location_id INTEGER NOT NULL REFERENCES locations(id) ON DELETE CASCADE,
    key_id      INTEGER NOT NULL REFERENCES api_keys(id),
    text        TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS weather_cache (
    cache_key  TEXT PRIMARY KEY,          -- напр. "current:49.8397,24.0297"
    payload    TEXT NOT NULL,             -- вже розібрана відповідь у JSON
    fetched_at REAL NOT NULL              -- unix-час отримання від Open-Meteo
);

CREATE TABLE IF NOT EXISTS request_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    key_id      INTEGER,                  -- NULL, якщо ключ відсутній/неправильний
    method      TEXT NOT NULL,
    path        TEXT NOT NULL,
    status      INTEGER NOT NULL,
    duration_ms REAL NOT NULL,
    ts          TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_locations_key ON locations(key_id);
CREATE INDEX IF NOT EXISTS idx_notes_location ON notes(location_id);
CREATE INDEX IF NOT EXISTS idx_request_log_key ON request_log(key_id);
"""


def now_iso() -> str:
    """Поточний час UTC у форматі ISO 8601 (однаковий для всіх таблиць)."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(settings.db_path, timeout=10)
    # Рядки як словники: row["name"] замість row[2]
    conn.row_factory = sqlite3.Row
    # У SQLite зовнішні ключі (і ON DELETE CASCADE) вимкнені за замовчуванням
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_db():
    """Відкрити з'єднання, після блоку зберегти зміни і закрити.

    Якщо всередині сталася помилка — commit не виконується, зміни відкочуються.
    """
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """Створити папку для БД і всі таблиці (якщо їх ще нема)."""
    folder = os.path.dirname(settings.db_path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with get_db() as conn:
        # WAL дозволяє читати БД, поки інший запит пише лог
        conn.execute("PRAGMA journal_mode = WAL")
        conn.executescript(SCHEMA)
