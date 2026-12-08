"""CRUD місць і нотаток, ізоляція між ключами, валідація (422)."""

LVIV = {"name": "Львів", "country": "Україна", "latitude": 49.84, "longitude": 24.03}


def make_location(client, headers, body=LVIV):
    r = client.post("/api/v1/locations", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def test_location_crud(client, headers):
    loc = make_location(client, headers)
    assert loc["id"] and loc["name"] == "Львів" and loc["country"] == "Україна"

    assert client.get("/api/v1/locations", headers=headers).json() == [loc]
    assert client.get(f"/api/v1/locations/{loc['id']}", headers=headers).json() == loc

    # часткове оновлення: лише назва, координати лишаються
    r = client.put(f"/api/v1/locations/{loc['id']}", json={"name": "Lviv"}, headers=headers)
    assert r.status_code == 200
    assert r.json()["name"] == "Lviv"
    assert r.json()["latitude"] == 49.84

    r = client.delete(f"/api/v1/locations/{loc['id']}", headers=headers)
    assert r.status_code == 204
    assert client.get(f"/api/v1/locations/{loc['id']}", headers=headers).status_code == 404


def test_location_by_name_geocoded(client, headers):
    loc = make_location(client, headers, {"name": "Lviv"})
    assert loc["latitude"] == 49.83826
    assert loc["country"] == "Україна"


def test_location_validation_422(client, headers):
    bad_bodies = [
        {},                                               # нема назви
        {"name": ""},                                     # порожня назва
        {"name": "X", "latitude": 100, "longitude": 0},   # широта поза межами
        {"name": "X", "latitude": 10},                    # лише одна координата
    ]
    for body in bad_bodies:
        r = client.post("/api/v1/locations", json=body, headers=headers)
        assert r.status_code == 422, body
    loc = make_location(client, headers)
    r = client.put(f"/api/v1/locations/{loc['id']}", json={}, headers=headers)
    assert r.status_code == 422


def test_isolation_between_keys(client, headers, other_headers):
    loc = make_location(client, headers)
    note = client.post(f"/api/v1/locations/{loc['id']}/notes",
                       json={"text": "мій"}, headers=headers).json()

    # інший ключ не бачить і не може змінити чуже місце/нотатку
    assert client.get("/api/v1/locations", headers=other_headers).json() == []
    lid, nid = loc["id"], note["id"]
    assert client.get(f"/api/v1/locations/{lid}", headers=other_headers).status_code == 404
    assert client.put(f"/api/v1/locations/{lid}", json={"name": "x"},
                      headers=other_headers).status_code == 404
    assert client.delete(f"/api/v1/locations/{lid}", headers=other_headers).status_code == 404
    assert client.get(f"/api/v1/locations/{lid}/notes", headers=other_headers).status_code == 404
    assert client.get(f"/api/v1/locations/{lid}/current", headers=other_headers).status_code == 404
    assert client.put(f"/api/v1/notes/{nid}", json={"text": "x"},
                      headers=other_headers).status_code == 404
    assert client.delete(f"/api/v1/notes/{nid}", headers=other_headers).status_code == 404
    # у власника все на місці
    assert client.get(f"/api/v1/locations/{lid}", headers=headers).status_code == 200


def test_notes_crud(client, headers):
    loc = make_location(client, headers)
    url = f"/api/v1/locations/{loc['id']}/notes"

    r = client.post(url, json={"text": "Сьогодні сніг"}, headers=headers)
    assert r.status_code == 201
    note = r.json()
    assert {"id", "text", "created_at", "updated_at"} <= note.keys()

    assert client.get(url, headers=headers).json() == [note]

    r = client.put(f"/api/v1/notes/{note['id']}", json={"text": "Сніг розтанув"}, headers=headers)
    assert r.status_code == 200 and r.json()["text"] == "Сніг розтанув"

    assert client.post(url, json={"text": ""}, headers=headers).status_code == 422

    assert client.delete(f"/api/v1/notes/{note['id']}", headers=headers).status_code == 204
    assert client.get(url, headers=headers).json() == []


def test_notes_deleted_with_location(client, headers):
    loc = make_location(client, headers)
    note = client.post(f"/api/v1/locations/{loc['id']}/notes",
                       json={"text": "a"}, headers=headers).json()
    client.delete(f"/api/v1/locations/{loc['id']}", headers=headers)
    # ON DELETE CASCADE прибрав і нотатку
    assert client.delete(f"/api/v1/notes/{note['id']}", headers=headers).status_code == 404
