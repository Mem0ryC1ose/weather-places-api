"""Точка входу: створення FastAPI і підключення роутерів.

Запуск: uvicorn app.main:app --host 127.0.0.1 --port 8000
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.config import settings
from app.db import init_db
from app.routers import service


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
