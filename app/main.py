"""Точка входу: створення FastAPI і підключення роутерів.

Запуск: uvicorn app.main:app --host 127.0.0.1 --port 8000
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from app.auth import require_api_key
from app.config import settings
from app.db import init_db
from app.routers import locations, service


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # при старті створюємо таблиці, якщо їх ще нема
    yield


app = FastAPI(
    title="Weather Places API",
    version=settings.app_version,
    description="Погода для збережених місць (дані: Open-Meteo).",
    lifespan=lifespan,
)

# Службові ендпоінти — публічні
app.include_router(service.router)

# Основні ендпоінти — лише з ключем. Залежність на рівні роутера гарантує,
# що жоден ендпоінт не залишиться без перевірки.
protected = [Depends(require_api_key)]
app.include_router(locations.router, dependencies=protected)
