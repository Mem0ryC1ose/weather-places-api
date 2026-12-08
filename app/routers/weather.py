"""Погодні ендпоінти: геокодинг, поточна погода, прогноз, історія, порівняння."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app import weather
from app.auth import require_api_key
from app.db import get_db
from app.routers.locations import get_owned_location, location_to_dict

router = APIRouter(prefix="/api/v1", tags=["weather"])

MAX_HISTORY_DAYS = 31
MAX_COMPARE_IDS = 10


def load_location(key_id: int, location_id: int) -> dict:
    with get_db() as conn:
        return location_to_dict(get_owned_location(conn, key_id, location_id))


def set_source_headers(response: Response, cached: bool, stale: bool) -> None:
    """Для відповідей-масивів прапорці кешу передаємо в заголовках."""
    response.headers["X-Data-Source"] = weather.SOURCE
    response.headers["X-Cached"] = str(cached).lower()
    response.headers["X-Stale"] = str(stale).lower()


@router.get("/geocode")
def geocode(
    response: Response,
    q: str = Query(min_length=2, max_length=100, description="Назва міста, напр. Львів"),
    key_id: int = Depends(require_api_key),
):
    """Пошук міста за назвою (Open-Meteo Geocoding)."""
    results, cached, stale = weather.geocode(q.strip())
    set_source_headers(response, cached, stale)
    return results


@router.get("/locations/{location_id}/current")
def current_weather(location_id: int, key_id: int = Depends(require_api_key)):
    """Поточна погода для місця."""
    location = load_location(key_id, location_id)
    data, cached, stale = weather.current(location["latitude"], location["longitude"])
    return {
        "location": location,
        "current": data,
        "source": weather.SOURCE,
        "cached": cached,
        "stale": stale,
    }


@router.get("/locations/{location_id}/forecast")
def forecast(
    location_id: int,
    days: int = Query(default=3, ge=1, le=16, description="Кількість днів 1..16"),
    key_id: int = Depends(require_api_key),
):
    """Прогноз погоди на N днів."""
    location = load_location(key_id, location_id)
    data, cached, stale = weather.forecast(location["latitude"], location["longitude"], days)
    return {
        "location": location,
        "days": days,
        **data,  # daily, units, timezone
        "source": weather.SOURCE,
        "cached": cached,
        "stale": stale,
    }


@router.get("/locations/{location_id}/history")
def history(
    location_id: int,
    start: date = Query(description="Початкова дата YYYY-MM-DD"),
    end: date = Query(description="Кінцева дата YYYY-MM-DD (раніше за сьогодні)"),
    key_id: int = Depends(require_api_key),
):
    """Історична погода за період (до 31 дня)."""
    # Перевіряємо період до звернення в Open-Meteo, щоб не робити зайвих запитів
    if start > end:
        raise HTTPException(status_code=422, detail="start must be <= end")
    if end >= date.today():
        raise HTTPException(status_code=422, detail="end must be earlier than today")
    if end - start > timedelta(days=MAX_HISTORY_DAYS - 1):
        raise HTTPException(status_code=422, detail=f"period must be at most {MAX_HISTORY_DAYS} days")

    location = load_location(key_id, location_id)
    data, cached, stale = weather.history(
        location["latitude"], location["longitude"], start.isoformat(), end.isoformat()
    )
    return {
        "location": location,
        "start": start.isoformat(),
        "end": end.isoformat(),
        **data,
        "source": weather.SOURCE,
        "cached": cached,
        "stale": stale,
    }


def parse_ids(ids: str) -> list[int]:
    """"1, 2,3" -> [1, 2, 3]; некоректний рядок -> 422."""
    parts = [p.strip() for p in ids.split(",") if p.strip()]
    if not parts or not all(p.isdigit() for p in parts):
        raise HTTPException(status_code=422, detail="ids must be comma-separated integers, e.g. 1,2,3")
    result = list(dict.fromkeys(int(p) for p in parts))  # прибираємо дублікати, зберігаючи порядок
    if len(result) > MAX_COMPARE_IDS:
        raise HTTPException(status_code=422, detail=f"at most {MAX_COMPARE_IDS} ids")
    return result


@router.get("/compare")
def compare(
    response: Response,
    ids: str = Query(description="id місць через кому, напр. 1,2,3"),
    key_id: int = Depends(require_api_key),
):
    """Поточна погода кількох місць поряд."""
    items = []
    any_stale = False
    all_cached = True
    for location_id in parse_ids(ids):
        location = load_location(key_id, location_id)
        data, cached, stale = weather.current(location["latitude"], location["longitude"])
        items.append({"location": location, "current": data, "cached": cached, "stale": stale})
        any_stale = any_stale or stale
        all_cached = all_cached and cached
    set_source_headers(response, all_cached, any_stale)
    return items
