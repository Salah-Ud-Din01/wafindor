from tests.conftest import ADMIN


def test_requires_api_key(client):
    r = client.get("/devices")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "unauthorized"


def test_wrong_key(client):
    assert client.get("/devices", headers={"X-API-Key": "nope"}).status_code == 401


def test_register_and_list(client, device):
    r = client.get("/devices", headers=ADMIN)
    assert r.status_code == 200
    devices = r.json()
    assert len(devices) == 1
    assert devices[0]["name"] == "Pixel 8"
    # the key itself is never returned again
    assert "api_key" not in devices[0]
    assert devices[0]["api_key_prefix"].startswith("wfd_")


def test_device_key_cannot_admin(client, device):
    r = client.get("/devices", headers=device["headers"])
    assert r.status_code == 403


def test_device_me(client, device):
    r = client.get("/devices/me", headers=device["headers"])
    assert r.status_code == 200
    assert r.json()["id"] == device["id"]
    assert r.json()["last_seen_at"] is not None


def test_validation_error_shape(client):
    r = client.post("/devices", json={"name": ""}, headers=ADMIN)
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "validation_error"
    assert err["details"][0]["loc"][-1] == "name"


def test_get_missing_device(client):
    r = client.get("/devices/999", headers=ADMIN)
    assert r.status_code == 404


def test_rotate_key(client, device):
    r = client.post(f"/devices/{device['id']}/rotate-key", headers=ADMIN)
    assert r.status_code == 200
    new_key = r.json()["api_key"]
    assert client.get("/devices/me", headers=device["headers"]).status_code == 401
    assert client.get("/devices/me", headers={"X-API-Key": new_key}).status_code == 200


def test_delete_device_cascades(client, device, session):
    sid = session["id"]
    client.post(
        f"/sessions/{sid}/positions",
        json={"positions": [{"ts": 1, "x": 0, "y": 0}]},
        headers=device["headers"],
    )
    assert client.delete(f"/devices/{device['id']}", headers=ADMIN).status_code == 204
    assert client.get(f"/sessions/{sid}", headers=ADMIN).status_code == 404
    assert client.get("/stats/overview", headers=ADMIN).json()["sessions"] == 0
