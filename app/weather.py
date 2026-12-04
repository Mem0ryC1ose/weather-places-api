"""Клієнт Open-Meteo (зовнішнє джерело даних).

Open-Meteo безкоштовний і не потребує ключа.
Якщо Open-Meteo не відповів (таймаут 5 с / помилка) -> ProviderUnavailable,
а обробник у main.py перетворить це на відповідь 503.
"""
import httpx

SOURCE = "open-meteo"
TIMEOUT_SECONDS = 5.0

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

CURRENT_FIELDS = "temperature_2m,relative_humidity_2m,wind_speed_10m,weather_code"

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
    """Open-Meteo недоступний."""


def describe(code) -> str:
    return WMO_CODES.get(code, "Невідомо")


def _http_get(url: str, params: dict) -> dict:
    """Один HTTP-запит до Open-Meteo."""
    with httpx.Client(timeout=TIMEOUT_SECONDS) as client:
        response = client.get(url, params=params)
        response.raise_for_status()  # 4xx/5xx -> виняток httpx.HTTPStatusError
        return response.json()


def fetch(url: str, params: dict, parse):
    """Запит до Open-Meteo + перетворення відповіді функцією parse у наш формат."""
    try:
        return parse(_http_get(url, params))
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        # HTTPError — таймаут/мережа/5xx; ValueError — не JSON;
        # KeyError/TypeError — Open-Meteo повернув неочікувану структуру
        raise ProviderUnavailable()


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


def geocode(query: str, count: int = 5) -> list[dict]:
    params = {"name": query, "count": count, "language": "uk", "format": "json"}
    return fetch(GEOCODE_URL, params, _parse_geocode)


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


def current(lat: float, lon: float) -> dict:
    params = {"latitude": lat, "longitude": lon, "current": CURRENT_FIELDS, "timezone": "auto"}
    return fetch(FORECAST_URL, params, _parse_current)
