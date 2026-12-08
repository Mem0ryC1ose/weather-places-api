"""Клієнт Open-Meteo (зовнішнє джерело даних) + кеш у SQLite.

Open-Meteo безкоштовний і не потребує ключа. Щоб не смикати його на кожен
запит і щоб пережити його недоступність, відповіді кешуються в таблиці
weather_cache:
  * кеш свіжий (молодший за TTL)        -> віддаємо з кешу, cached=true;
  * кеш протух або відсутній            -> йдемо в Open-Meteo і оновлюємо кеш;
  * Open-Meteo не відповів (таймаут 5 с / помилка):
      є хоч якийсь кеш (навіть старий)  -> віддаємо його зі stale=true;
      кешу нема                         -> ProviderUnavailable (роутер дасть 503).
"""
import json
import time

import httpx

from app.db import get_db

SOURCE = "open-meteo"
TIMEOUT_SECONDS = 5.0

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

# Час життя кешу (секунди): поточна погода змінюється швидко, історія — ніколи
TTL_CURRENT = 10 * 60
TTL_FORECAST = 30 * 60
TTL_HISTORY = 24 * 60 * 60
TTL_GEOCODE = 24 * 60 * 60

CURRENT_FIELDS = "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code"
DAILY_FIELDS = "temperature_2m_max,temperature_2m_min,precipitation_sum,weather_code"

# Коди погоди WMO, які повертає Open-Meteo, -> опис українською
WMO_CODES = {
    0: "Ясно", 1: "Переважно ясно", 2: "Мінлива хмарність", 3: "Хмарно",
    45: "Туман", 48: "Туман з інеєм",
    51: "Легка мряка", 53: "Мряка", 55: "Сильна мряка",
    56: "Крижана мряка", 57: "Сильна крижана мряка",
    61: "Невеликий дощ", 63: "Дощ", 65: "Сильний дощ",
    66: "Крижаний дощ", 67: "Сильний крижаний дощ",
    71: "Невеликий сніг", 73: "Сніг", 75: "Сильний сніг", 77: "Снігові зерна",
    80: "Невеликі зливи", 81: "Зливи", 82: "Сильні зливи",
    85: "Снігопад", 86: "Сильний снігопад",
    95: "Гроза", 96: "Гроза з градом", 99: "Сильна гроза з градом",
}


class ProviderUnavailable(Exception):
    """Open-Meteo недоступний, і в кеші нічого нема."""


def describe(code) -> str:
    return WMO_CODES.get(code, "Невідомо")


def _http_get(url: str, params: dict) -> dict:
    """Один HTTP-запит до Open-Meteo. У тестах цю функцію підміняють."""
    with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
        response = client.get(url, params=params)
        response.raise_for_status()  # 4xx/5xx -> виняток httpx.HTTPStatusError
        return response.json()


def _read_cache(cache_key: str):
    with get_db() as conn:
        return conn.execute(
            "SELECT payload, fetched_at FROM weather_cache WHERE cache_key = ?", (cache_key,)
        ).fetchone()


def _write_cache(cache_key: str, data) -> None:
    with get_db() as conn:
        # INSERT OR REPLACE: якщо запис із таким ключем є — перезаписуємо
        conn.execute(
            "INSERT OR REPLACE INTO weather_cache (cache_key, payload, fetched_at) VALUES (?, ?, ?)",
            (cache_key, json.dumps(data, ensure_ascii=False), time.time()),
        )


def fetch_cached(cache_key: str, url: str, params: dict, ttl: int, parse):
    """Отримати дані з кешу або з Open-Meteo.

    parse — функція, що перетворює сиру відповідь Open-Meteo у наш формат.
    Повертає (дані, cached, stale).
    """
    row = _read_cache(cache_key)
    if row is not None and time.time() - row["fetched_at"] < ttl:
        return json.loads(row["payload"]), True, False

    try:
        data = parse(_http_get(url, params))
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        # HTTPError — таймаут/мережа/5xx; ValueError — не JSON;
        # KeyError/TypeError — Open-Meteo повернув неочікувану структуру
        if row is not None:
            return json.loads(row["payload"]), True, True
        raise ProviderUnavailable()

    _write_cache(cache_key, data)
    return data, False, False


def _coords(lat: float, lon: float) -> str:
    # Округлюємо до 4 знаків (~10 м), щоб однакові місця мали однаковий ключ кешу
    return f"{lat:.4f},{lon:.4f}"


# ---------- Геокодинг: назва міста -> координати ----------

def _parse_geocode(raw: dict) -> list[dict]:
    # Якщо нічого не знайдено, Open-Meteo не повертає поле "results" взагалі
    return [
        {
            "name": item["name"],
            "admin1": item.get("admin1"),  # область
            "country": item.get("country"),
            "latitude": item["latitude"],
            "longitude": item["longitude"],
        }
        for item in raw.get("results", [])
    ]


def geocode(query: str, count: int = 5):
    params = {"name": query, "count": count, "language": "uk", "format": "json"}
    cache_key = f"geocode:{query.strip().lower()}:{count}"
    return fetch_cached(cache_key, GEOCODE_URL, params, TTL_GEOCODE, _parse_geocode)


# ---------- Поточна погода ----------

def _parse_current(raw: dict) -> dict:
    current = raw["current"]
    return {
        "time": current["time"],
        "temperature_2m": current["temperature_2m"],
        "relative_humidity_2m": current["relative_humidity_2m"],
        "wind_speed_10m": current["wind_speed_10m"],
        "weather_code": current["weather_code"],
        "description": describe(current["weather_code"]),
        "units": raw.get("current_units", {}),
        "timezone": raw.get("timezone"),
    }


def current(lat: float, lon: float):
    params = {"latitude": lat, "longitude": lon, "current": CURRENT_FIELDS, "timezone": "auto"}
    cache_key = f"current:{_coords(lat, lon)}"
    return fetch_cached(cache_key, FORECAST_URL, params, TTL_CURRENT, _parse_current)


# ---------- Прогноз та історія (щоденні дані) ----------

def _parse_daily(raw: dict) -> dict:
    """Open-Meteo віддає daily як окремі масиви по кожному полю;
    перетворюємо їх у список об'єктів «один день = один об'єкт»."""
    daily = raw["daily"]
    days = []
    for i, date in enumerate(daily["time"]):
        code = daily["weather_code"][i]
        days.append({
            "date": date,
            "temperature_2m_max": daily["temperature_2m_max"][i],
            "temperature_2m_min": daily["temperature_2m_min"][i],
            "precipitation_sum": daily["precipitation_sum"][i],
            "weather_code": code,
            "description": describe(code) if code is not None else None,
        })
    return {"daily": days, "units": raw.get("daily_units", {}), "timezone": raw.get("timezone")}


def forecast(lat: float, lon: float, days: int):
    params = {
        "latitude": lat, "longitude": lon, "daily": DAILY_FIELDS,
        "timezone": "auto", "forecast_days": days,
    }
    cache_key = f"forecast:{_coords(lat, lon)}:{days}"
    return fetch_cached(cache_key, FORECAST_URL, params, TTL_FORECAST, _parse_daily)


def history(lat: float, lon: float, start: str, end: str):
    params = {
        "latitude": lat, "longitude": lon, "start_date": start, "end_date": end,
        "daily": DAILY_FIELDS, "timezone": "auto",
    }
    cache_key = f"history:{_coords(lat, lon)}:{start}:{end}"
    return fetch_cached(cache_key, ARCHIVE_URL, params, TTL_HISTORY, _parse_daily)
