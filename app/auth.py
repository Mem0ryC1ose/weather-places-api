"""Автентифікація за ключем API (заголовок X-API-Key).

У БД зберігається лише SHA-256 хеш ключа: навіть якщо файл БД викрадуть,
самих ключів там нема. При запиті хешуємо отриманий ключ і шукаємо хеш.
"""
import hashlib
import secrets

from fastapi import HTTPException, Request, Response, Security
from fastapi.security import APIKeyHeader

from app import ratelimit
from app.config import settings
from app.db import get_db, now_iso

# APIKeyHeader додає кнопку "Authorize" у Swagger (/docs).
# auto_error=False — щоб відсутній ключ давав наш 401, а не стандартний 403.
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def hash_key(plain_key: str) -> str:
    return hashlib.sha256(plain_key.encode("utf-8")).hexdigest()


def create_api_key(name: str) -> str:
    """Створити новий ключ. Повертає сам ключ — показати його можна лише один раз."""
    plain_key = "wp_" + secrets.token_urlsafe(24)  # криптографічно стійкий випадковий рядок
    with get_db() as conn:
        conn.execute(
            "INSERT INTO api_keys (name, key_hash, created_at, is_active) VALUES (?, ?, ?, 1)",
            (name, hash_key(plain_key), now_iso()),
        )
    return plain_key


def find_key_id(plain_key: str) -> int | None:
    """Знайти id активного ключа за його значенням або None."""
    with get_db() as conn:
        row = conn.execute(
            "SELECT id FROM api_keys WHERE key_hash = ? AND is_active = 1",
            (hash_key(plain_key),),
        ).fetchone()
    return row["id"] if row else None


def require_api_key(
    request: Request,
    response: Response,
    api_key: str | None = Security(api_key_header),
) -> int:
    """Залежність FastAPI: пускає далі лише запити з правильним ключем.

    1) немає ключа / ключ неправильний -> 401;
    2) ключ правильний, але перевищено ліміт -> 429;
    3) інакше повертає key_id, за яким роутери фільтрують дані.
    """
    key_id = find_key_id(api_key) if api_key else None
    if key_id is None:
        raise HTTPException(status_code=401, detail="Invalid or missing API key")

    # Запам'ятовуємо ключ у стані запиту — його прочитає middleware логування
    request.state.key_id = key_id

    limit = settings.rate_limit_per_min
    allowed, remaining, retry_after = ratelimit.hit(key_id, limit)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={
                "Retry-After": str(retry_after),
                "X-RateLimit-Limit": str(limit),
                "X-RateLimit-Remaining": "0",
            },
        )

    # Ці заголовки FastAPI додасть до успішної відповіді
    response.headers["X-RateLimit-Limit"] = str(limit)
    response.headers["X-RateLimit-Remaining"] = str(remaining)
    return key_id
