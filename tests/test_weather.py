"""Погодні ендпоінти з підміненим Open-Meteo: кеш, stale, 503."""
import time
from datetime import date, timedelta

from app.db import get_db

LVIV = {"name": "Львів", "latitude": 49.84, "longitude": 24.03}


def make_location(client, headers):
    return client.post("/api/v1/locations", json=LVIV, headers=headers).json()


def test_geocode(client, headers):
    r = client.get("/api/v1/geocode?q=Lviv", headers=headers)
    assert r.status_code == 200
    items = r.json()
    assert isinstance(items, list)
    assert {"name", "admin1", "country", "latitude", "longitude"} <= items[0].keys()


def test_geocode_validation(client, headers):
    assert client.get("/api/v1/geocode", headers=headers).status_code == 422
    assert client.get("/api/v1/geocode?q=a", headers=headers).status_code == 422


def test_current_and_cache_hit(client, headers, fake_meteo):
    loc = make_location(client, headers)
    url = f"/api/v1/locations/{loc['id']}/current"

    r = client.get(url, headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data["current"]["temperature_2m"] == 2.5
    assert data["current"]["weather_code"] == 3
    assert data["source"] == "open-meteo"
    assert data["cached"] is False and data["stale"] is False
    assert fake_meteo.calls == 1

    # другий запит — з кешу, в Open-Meteo не ходимо
    data = client.get(url, headers=headers).json()
    assert data["cached"] is True
    assert fake_meteo.calls == 1


def test_forecast(client, headers):
    loc = make_location(client, headers)
    r = client.get(f"/api/v1/locations/{loc['id']}/forecast?days=2", headers=headers)
    assert r.status_code == 200
    day = r.json()["daily"][0]
    assert day == {**day, "date": "2026-12-01", "temperature_2m_max": 3.0,
                   "temperature_2m_min": -1.0, "precipitation_sum": 0.0, "weather_code": 3}
    bad = client.get(f"/api/v1/locations/{loc['id']}/forecast?days=17", headers=headers)
    assert bad.status_code == 422


def test_history(client, headers):
    loc = make_location(client, headers)
    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=6)
    url = f"/api/v1/locations/{loc['id']}/history"
    r = client.get(f"{url}?start={start}&end={end}", headers=headers)
    assert r.status_code == 200
    assert len(r.json()["daily"]) == 2

    # end не може бути сьогодні; період не більше 31 дня; start <= end
    today = date.today()
    assert client.get(f"{url}?start={start}&end={today}", headers=headers).status_code == 422
    long_start = end - timedelta(days=40)
    assert client.get(f"{url}?start={long_start}&end={end}", headers=headers).status_code == 422
    assert client.get(f"{url}?start={end}&end={start}", headers=headers).status_code == 422


def test_compare(client, headers):
    a = make_location(client, headers)
    b = client.post("/api/v1/locations", json={**LVIV, "name": "Київ", "latitude": 50.45},
                    headers=headers).json()
    r = client.get(f"/api/v1/compare?ids={a['id']},{b['id']}", headers=headers)
    assert r.status_code == 200
    items = r.json()
    assert [i["location"]["id"] for i in items] == [a["id"], b["id"]]
    assert items[0]["current"]["temperature_2m"] == 2.5
    assert client.get("/api/v1/compare?ids=abc", headers=headers).status_code == 422


def test_provider_down_returns_stale_cache(client, headers, fake_meteo):
    loc = make_location(client, headers)
    url = f"/api/v1/locations/{loc['id']}/current"
    client.get(url, headers=headers)  # заповнили кеш

    # робимо кеш «протухлим» і вимикаємо провайдера
    with get_db() as conn:
        conn.execute("UPDATE weather_cache SET fetched_at = ?", (time.time() - 3600,))
    fake_meteo.down = True

    r = client.get(url, headers=headers)
    assert r.status_code == 200
    assert r.json()["stale"] is True
    assert r.json()["current"]["temperature_2m"] == 2.5


def test_provider_down_without_cache_503(client, headers, fake_meteo):
    loc = make_location(client, headers)
    fake_meteo.down = True
    r = client.get(f"/api/v1/locations/{loc['id']}/current", headers=headers)
    assert r.status_code == 503
    assert r.json() == {"detail": "Weather provider unavailable"}
    # додати місце лише за назвою без геокодингу теж не вийде
    r = client.post("/api/v1/locations", json={"name": "Odesa"}, headers=headers)
    assert r.status_code == 503
