"""Службові ендпоінти: розповідають про сам сервіс. Публічні (без ключа)."""
import sqlite3

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from app.db import get_db
from app.version import get_version_info

router = APIRouter(tags=["service"])


@router.get("/health")
def health():
    """Чи працює сервіс і чи доступна база даних."""
    try:
        with get_db() as conn:
            conn.execute("SELECT 1")
    except sqlite3.Error:
        return JSONResponse(status_code=503, content={"status": "error", "db": "error"})
    return {"status": "ok", "db": "ok"}


@router.get("/version")
def version():
    """Версія застосунку і git-хеш коміту."""
    return get_version_info()


@router.get("/about")
def about():
    """Автор сервісу: ім'я та група."""
    return {"name": "Гнатів Остап", "group": "КІСК-12", "project": "Weather Places API"}


@router.get("/endpoints")
def endpoints(request: Request):
    """Карта ендпоінтів: генерується автоматично з маршрутів застосунку."""
    items = []
    for route in request.app.routes:
        if isinstance(route, APIRoute):
            # Опис беремо з першого рядка docstring функції-обробника
            description = (route.description or route.name).strip().splitlines()[0]
            for method in sorted(route.methods):
                items.append({
                    "method": method,
                    "path": route.path,
                    "description": description,
                    "auth": route.path.startswith("/api/"),  # /api/v1/* потребують ключ
                })
        else:
            # Вбудовані маршрути FastAPI: /docs, /openapi.json, /redoc
            items.append({
                "method": "GET",
                "path": route.path,
                "description": "Swagger / OpenAPI (вбудовано у FastAPI)",
                "auth": False,
            })
    return {"count": len(items), "endpoints": items}
