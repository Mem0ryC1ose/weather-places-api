"""Погодні ендпоінти (дані з Open-Meteo)."""
from fastapi import APIRouter, Depends, Query

from app import weather
from app.auth import require_api_key
from app.db import get_db
from app.routers.locations import get_owned_location, location_to_dict

router = APIRouter(prefix="/api/v1", tags=["weather"])


def load_location(key_id: int, location_id: int) -> dict:
    with get_db() as conn:
        return location_to_dict(get_owned_location(conn, key_id, location_id))


@router.get("/geocode")
def geocode(
    q: str = Query(min_length=2, max_length=100, description="Назва міста, напр. Львів"),
    key_id: int = Depends(require_api_key),
):
    """Пошук міста за назвою (Open-Meteo Geocoding)."""
    return weather.geocode(q.strip())


@router.get("/locations/{location_id}/current")
def current_weather(location_id: int, key_id: int = Depends(require_api_key)):
    """Поточна погода для місця."""
    location = load_location(key_id, location_id)
    return {
        "location": location,
        "current": weather.current(location["latitude"], location["longitude"]),
        "source": weather.SOURCE,
    }
