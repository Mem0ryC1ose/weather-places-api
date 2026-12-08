"""Точка входу: створення FastAPI, middleware, підключення роутерів.

Запуск: uvicorn app.main:app --host 127.0.0.1 --port 8000
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.auth import require_api_key
from app.config import settings
from app.db import init_db
from app.logging_mw import log_requests
from app.routers import locations, notes, service, stats, weather as weather_router
from app.weather import ProviderUnavailable


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()  # при старті створюємо таблиці, якщо їх ще нема
    yield


app = FastAPI(
    title="Weather Places API",
    version=settings.app_version,
    description="Погода для збережених місць (дані: Open-Meteo). "
                "Ендпоінти /api/v1/* потребують заголовок X-API-Key.",
    lifespan=lifespan,
)

# Middleware: останній доданий — зовнішній. CORS зовнішній, тому preflight-запити
# OPTIONS обробляє одразу він: без ключа, без ліміту і без запису в лог.
app.middleware("http")(log_requests)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["X-API-Key", "Content-Type"],
    # Щоб JS фронтенду міг прочитати ці заголовки відповіді
    expose_headers=["X-RateLimit-Limit", "X-RateLimit-Remaining", "Retry-After",
                    "X-Data-Source", "X-Cached", "X-Stale"],
)


@app.exception_handler(ProviderUnavailable)
async def provider_unavailable_handler(request: Request, exc: ProviderUnavailable):
    # Open-Meteo не відповів і кешу нема — чесно кажемо, що джерело недоступне
    return JSONResponse(status_code=503, content={"detail": "Weather provider unavailable"})


# Службові ендпоінти — публічні
app.include_router(service.router)

# Основні ендпоінти — лише з ключем. Залежність на рівні роутера гарантує,
# що жоден ендпоінт не залишиться без перевірки. (Обробники теж оголошують
# Depends(require_api_key), щоб отримати key_id; FastAPI кешує результат
# залежності в межах запиту, тож перевірка виконується лише один раз.)
protected = [Depends(require_api_key)]
app.include_router(locations.router, dependencies=protected)
app.include_router(weather_router.router, dependencies=protected)
app.include_router(notes.router, dependencies=protected)
app.include_router(stats.router, dependencies=protected)
