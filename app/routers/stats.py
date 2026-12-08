"""Статистика запитів поточного ключа (дані з таблиці request_log)."""
from fastapi import APIRouter, Depends

from app.auth import require_api_key
from app.db import get_db

router = APIRouter(prefix="/api/v1", tags=["stats"])


@router.get("/stats/me")
def my_stats(key_id: int = Depends(require_api_key)):
    """Скільки запитів зробив мій ключ, по ендпоінтах, останні 10."""
    # Поточний запит ще не в лозі: middleware запише його після відповіді
    with get_db() as conn:
        key = conn.execute(
            "SELECT name, created_at FROM api_keys WHERE id = ?", (key_id,)
        ).fetchone()
        total = conn.execute(
            "SELECT COUNT(*) FROM request_log WHERE key_id = ?", (key_id,)
        ).fetchone()[0]
        by_endpoint = conn.execute(
            "SELECT method, path, COUNT(*) AS count FROM request_log WHERE key_id = ? "
            "GROUP BY method, path ORDER BY count DESC LIMIT 20",
            (key_id,),
        ).fetchall()
        by_status = conn.execute(
            "SELECT status, COUNT(*) AS count FROM request_log WHERE key_id = ? "
            "GROUP BY status ORDER BY status",
            (key_id,),
        ).fetchall()
        last = conn.execute(
            "SELECT method, path, status, duration_ms, ts FROM request_log WHERE key_id = ? "
            "ORDER BY id DESC LIMIT 10",
            (key_id,),
        ).fetchall()

    return {
        "key_name": key["name"],
        "key_created_at": key["created_at"],
        "total_requests": total,
        "by_endpoint": [dict(r) for r in by_endpoint],
        "by_status": [dict(r) for r in by_status],
        "last_requests": [dict(r) for r in last],
    }
