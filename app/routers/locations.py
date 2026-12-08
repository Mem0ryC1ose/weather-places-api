"""CRUD збережених місць. Кожен ключ бачить і змінює лише свої місця."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app import weather
from app.auth import require_api_key
from app.db import get_db, now_iso

router = APIRouter(prefix="/api/v1", tags=["locations"])


class LocationCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)  # " Львів " -> "Львів"

    name: str = Field(min_length=1, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def coords_together(self):
        # Одна координата без іншої не має сенсу
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be given together")
        return self


class LocationUpdate(BaseModel):
    """Часткове оновлення: передаються лише поля, які треба змінити."""
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=100)
    country: str | None = Field(default=None, max_length=100)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def check_fields(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be given together")
        if not self.model_fields_set:
            raise ValueError("nothing to update")
        return self


def location_to_dict(row: sqlite3.Row) -> dict:
    # key_id назовні не віддаємо — це внутрішня інформація
    return {
        "id": row["id"],
        "name": row["name"],
        "country": row["country"],
        "latitude": row["latitude"],
        "longitude": row["longitude"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def get_owned_location(conn: sqlite3.Connection, key_id: int, location_id: int) -> sqlite3.Row:
    """Знайти місце, що належить цьому ключу. Чуже або неіснуюче -> 404.

    Для чужого id теж 404 (а не 403), щоб не підказувати, що такий id існує.
    """
    row = conn.execute(
        "SELECT * FROM locations WHERE id = ? AND key_id = ?", (location_id, key_id)
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail="Location not found")
    return row


@router.get("/locations")
def list_locations(key_id: int = Depends(require_api_key)):
    """Список моїх місць."""
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM locations WHERE key_id = ? ORDER BY id", (key_id,)
        ).fetchall()
    return [location_to_dict(r) for r in rows]


@router.post("/locations", status_code=status.HTTP_201_CREATED)
def create_location(body: LocationCreate, key_id: int = Depends(require_api_key)):
    """Додати місце: за назвою (координати через геокодинг) або з координатами."""
    latitude, longitude, country = body.latitude, body.longitude, body.country

    if latitude is None:
        # Координат нема — шукаємо місто в Open-Meteo Geocoding, беремо перший результат
        results, _cached, _stale = weather.geocode(body.name, count=1)
        if not results:
            raise HTTPException(status_code=404, detail="Place not found")
        latitude = results[0]["latitude"]
        longitude = results[0]["longitude"]
        country = country or results[0]["country"]

    now = now_iso()
    with get_db() as conn:
        cursor = conn.execute(
            "INSERT INTO locations (key_id, name, country, latitude, longitude, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (key_id, body.name, country, latitude, longitude, now, now),
        )
        row = get_owned_location(conn, key_id, cursor.lastrowid)
    return location_to_dict(row)


@router.get("/locations/{location_id}")
def get_location(location_id: int, key_id: int = Depends(require_api_key)):
    """Одне місце за id."""
    with get_db() as conn:
        row = get_owned_location(conn, key_id, location_id)
    return location_to_dict(row)


@router.put("/locations/{location_id}")
def update_location(location_id: int, body: LocationUpdate, key_id: int = Depends(require_api_key)):
    """Змінити назву, країну та/або координати місця."""
    with get_db() as conn:
        old = get_owned_location(conn, key_id, location_id)
        # Поля, яких нема в запиті, залишаємо як були
        name = body.name if body.name is not None else old["name"]
        country = body.country if "country" in body.model_fields_set else old["country"]
        latitude = body.latitude if body.latitude is not None else old["latitude"]
        longitude = body.longitude if body.longitude is not None else old["longitude"]
        conn.execute(
            "UPDATE locations SET name = ?, country = ?, latitude = ?, longitude = ?, updated_at = ? "
            "WHERE id = ? AND key_id = ?",
            (name, country, latitude, longitude, now_iso(), location_id, key_id),
        )
        row = get_owned_location(conn, key_id, location_id)
    return location_to_dict(row)


@router.delete("/locations/{location_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_location(location_id: int, key_id: int = Depends(require_api_key)):
    """Видалити місце (його нотатки видаляються каскадно)."""
    with get_db() as conn:
        get_owned_location(conn, key_id, location_id)
        conn.execute("DELETE FROM locations WHERE id = ? AND key_id = ?", (location_id, key_id))
