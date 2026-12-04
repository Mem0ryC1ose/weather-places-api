"""Погодні ендпоінти (дані з Open-Meteo)."""
from fastapi import APIRouter, Depends, Query

from app import weather
from app.auth import require_api_key

router = APIRouter(prefix="/api/v1", tags=["weather"])


@router.get("/geocode")
def geocode(
    q: str = Query(min_length=2, max_length=100, description="Назва міста, напр. Львів"),
    key_id: int = Depends(require_api_key),
):
    """Пошук міста за назвою (Open-Meteo Geocoding)."""
    return weather.geocode(q.strip())
