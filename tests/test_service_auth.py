"""Службові ендпоінти, автентифікація, rate limit, логування, CORS."""
from app.config import settings
from app.db import get_db


def test_health_public(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": "ok"}


def test_version_public(client):
    r = client.get("/version")
    assert r.status_code == 200
    data = r.json()
    assert data["version"] == settings.app_version
    assert data["git_commit"]  # хеш або "unknown", але поле є


def test_endpoints_public(client):
    r = client.get("/endpoints")
    assert r.status_code == 200
    paths = {(e["method"], e["path"]) for e in r.json()["endpoints"]}
    assert ("GET", "/api/v1/locations") in paths
    assert ("DELETE", "/api/v1/notes/{note_id}") in paths
    # основних (з ключем) ендпоінтів має бути не менше 10
    protected = [e for e in r.json()["endpoints"] if e["auth"]]
    assert len(protected) >= 10


def test_no_key_401(client):
    r = client.get("/api/v1/locations")
    assert r.status_code == 401
    assert r.json() == {"detail": "Invalid or missing API key"}


def test_bad_key_401(client, key):
    r = client.get("/api/v1/locations", headers={"X-API-Key": "wrong"})
    assert r.status_code == 401


def test_all_main_endpoints_need_key(client):
    urls = [
        ("get", "/api/v1/geocode?q=Lviv"), ("get", "/api/v1/locations"),
        ("get", "/api/v1/locations/1"), ("delete", "/api/v1/locations/1"),
        ("get", "/api/v1/locations/1/current"), ("get", "/api/v1/locations/1/forecast"),
        ("get", "/api/v1/compare?ids=1"), ("get", "/api/v1/locations/1/notes"),
        ("delete", "/api/v1/notes/1"), ("get", "/api/v1/stats/me"),
    ]
    for method, url in urls:
        assert getattr(client, method)(url).status_code == 401, url


def test_rate_limit_429(client, headers, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_min", 3)
    for i in range(3):
        r = client.get("/api/v1/locations", headers=headers)
        assert r.status_code == 200
        assert r.headers["X-RateLimit-Remaining"] == str(2 - i)
    r = client.get("/api/v1/locations", headers=headers)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) > 0
    # службові ендпоінти лімітом не обмежені
    assert client.get("/health").status_code == 200


def test_rate_limit_per_key(client, headers, other_headers, monkeypatch):
    monkeypatch.setattr(settings, "rate_limit_per_min", 1)
    assert client.get("/api/v1/locations", headers=headers).status_code == 200
    assert client.get("/api/v1/locations", headers=headers).status_code == 429
    # інший ключ має свій лічильник
    assert client.get("/api/v1/locations", headers=other_headers).status_code == 200


def test_request_log(client, headers):
    client.get("/api/v1/locations", headers=headers)
    client.get("/api/v1/locations")  # без ключа
    with get_db() as conn:
        rows = conn.execute(
            "SELECT key_id, method, path, status FROM request_log ORDER BY id"
        ).fetchall()
    logged = [(r["key_id"] is not None, r["method"], r["path"], r["status"]) for r in rows]
    assert (True, "GET", "/api/v1/locations", 200) in logged
    assert (False, "GET", "/api/v1/locations", 401) in logged


def test_stats_me(client, headers):
    client.get("/api/v1/locations", headers=headers)
    r = client.get("/api/v1/stats/me", headers=headers)
    assert r.status_code == 200
    data = r.json()
    assert data["total_requests"] >= 1
    assert data["last_requests"][0]["path"] == "/api/v1/locations"


def test_cors_preflight_without_key(client, monkeypatch):
    origin = settings.cors_origins[0]
    monkeypatch.setattr(settings, "rate_limit_per_min", 1)
    r = client.options("/api/v1/locations", headers={
        "Origin": origin,
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "X-API-Key",
    })
    assert r.status_code == 200
    assert r.headers["access-control-allow-origin"] == origin
    assert "x-api-key" in r.headers["access-control-allow-headers"].lower()
    # preflight не пишеться в лог і не з'їдає ліміт
    with get_db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM request_log").fetchone()[0] == 0


def test_about_public(client):
    r = client.get("/about")
    assert r.status_code == 200
    assert r.json()["group"] == "КІСК-12"
