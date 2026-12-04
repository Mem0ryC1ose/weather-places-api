"""Клієнт Open-Meteo (зовнішнє джерело даних).

Open-Meteo безкоштовний і не потребує ключа.
Якщо Open-Meteo не відповів (таймаут 5 с / помилка) -> ProviderUnavailable,
а обробник у main.py перетворить це на відповідь 503.
"""
import httpx

SOURCE = "open-meteo"
TIMEOUT_SECONDS = 5.0

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"


class ProviderUnavailable(Exception):
    """Open-Meteo недоступний."""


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
