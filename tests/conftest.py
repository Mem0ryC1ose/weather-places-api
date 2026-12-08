"""Спільні фікстури для тестів.

Кожен тест отримує власну тимчасову БД, обнулений rate limit
і підмінений запит до Open-Meteo (тести не ходять в інтернет).
"""
import httpx
import pytest
from fastapi.testclient import TestClient

from app import ratelimit, weather
from app.auth import create_api_key
from app.config import settings
from app.db import init_db
from app.main import app


class FakeOpenMeteo:
    """Замість справжнього HTTP-запиту повертає заготовлені відповіді.

    calls — скільки разів «ходили» в Open-Meteo (для перевірки кешу);
    down=True імітує недоступність провайдера (таймаут).
    """

    def __init__(self):
        self.calls = 0
        self.down = False

    def __call__(self, url, params):
        self.calls += 1
        if self.down:
            raise httpx.ConnectTimeout("simulated timeout")
        if url == weather.GEOCODE_URL:
            return {"results": [{
                "name": "Львів", "admin1": "Львівська область", "country": "Україна",
                "latitude": 49.83826, "longitude": 24.02324,
            }]}
        if url == weather.FORECAST_URL and "current" in params:
            return {
                "timezone": "Europe/Kyiv",
                "current_units": {"temperature_2m": "°C"},
                "current": {
                    "time": "2026-12-03T12:00", "temperature_2m": 2.5,
                    "relative_humidity_2m": 80, "wind_speed_10m": 10.1, "weather_code": 3,
                },
            }
        # forecast або archive — щоденні дані
        return {
            "timezone": "Europe/Kyiv",
            "daily_units": {"temperature_2m_max": "°C"},
            "daily": {
                "time": ["2026-12-01", "2026-12-02"],
                "temperature_2m_max": [3.0, 4.0],
                "temperature_2m_min": [-1.0, 0.5],
                "precipitation_sum": [0.0, 1.2],
                "weather_code": [3, 61],
            },
        }


@pytest.fixture
def fake_meteo(monkeypatch):
    fake = FakeOpenMeteo()
    monkeypatch.setattr(weather, "_http_get", fake)
    return fake


@pytest.fixture
def client(tmp_path, monkeypatch, fake_meteo):
    # Окрема БД на кожен тест — тести не впливають один на одного
    monkeypatch.setattr(settings, "db_path", str(tmp_path / "test.db"))
    monkeypatch.setattr(settings, "rate_limit_per_min", 1000)
    ratelimit.reset()
    init_db()
    with TestClient(app) as c:
        yield c
    ratelimit.reset()


@pytest.fixture
def key(client):
    return create_api_key("test-user")


@pytest.fixture
def headers(key):
    return {"X-API-Key": key}


@pytest.fixture
def other_headers(client):
    return {"X-API-Key": create_api_key("other-user")}
