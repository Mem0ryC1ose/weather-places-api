"""Middleware, що записує кожен запит у таблицю request_log.

Пишемо: хто (key_id), коли (ts), що (method + path), результат (status)
і скільки тривало (duration_ms). Записуються і відхилені запити (401, 429).
"""
import sqlite3
import time

from fastapi import Request
from starlette.concurrency import run_in_threadpool

from app.db import get_db, now_iso


def write_log(key_id, method: str, path: str, status: int, duration_ms: float) -> None:
    try:
        with get_db() as conn:
            conn.execute(
                "INSERT INTO request_log (key_id, method, path, status, duration_ms, ts) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (key_id, method, path, status, duration_ms, now_iso()),
            )
    except sqlite3.Error:
        # Збій логування не повинен ламати відповідь користувачу
        pass


async def log_requests(request: Request, call_next):
    start = time.perf_counter()
    status = 500  # якщо обробник впаде з винятком, у лог піде 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        duration_ms = round((time.perf_counter() - start) * 1000, 1)
        # key_id кладе туди залежність require_api_key; для публічних запитів його нема
        key_id = getattr(request.state, "key_id", None)
        # Запис у SQLite — блокуюча операція, тому виконуємо її в окремому потоці
        await run_in_threadpool(
            write_log, key_id, request.method, request.url.path, status, duration_ms
        )
