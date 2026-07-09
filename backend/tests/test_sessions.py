from tests.conftest import ADMIN


def test_start_session(session):
    assert session["status"] == "active"
    assert session["step_count"] == 0


def test_admin_cannot_start_session(client):
    assert client.post("/sessions", json={}, headers=ADMIN).status_code == 403


def test_new_session_closes_old_one(client, device, session):
    r = client.post("/sessions", json={}, headers=device["headers"])
    assert r.status_code == 201
    old = client.get(f"/sessions/{session['id']}", headers=ADMIN).json()
    assert old["status"] == "stopped"


def test_list_and_filter(client, device, session):
    r = client.get("/sessions", headers=ADMIN)
    assert r.json()["total"] == 1
    r = client.get("/sessions", params={"status": "stopped"}, headers=ADMIN)
    assert r.json()["total"] == 0
    r = client.get("/sessions", params={"device_id": device["id"]}, headers=ADMIN)
    assert r.json()["items"][0]["id"] == session["id"]


def test_device_only_sees_own_sessions(client, device, session):
    other = client.post("/devices", json={"name": "other"}, headers=ADMIN).json()
    other_h = {"X-API-Key": other["api_key"]}
    assert client.get("/sessions", headers=other_h).json()["total"] == 0
    assert client.get(f"/sessions/{session['id']}", headers=other_h).status_code == 404


def test_session_detail(client, session):
    r = client.get(f"/sessions/{session['id']}", headers=ADMIN)
    body = r.json()
    assert body["device_name"] == "Pixel 8"
    assert body["reading_count"] == 0
    assert body["duration_s"] >= 0


def test_stop_session_is_idempotent(client, device, session):
    url = f"/sessions/{session['id']}/stop"
    r1 = client.patch(url, headers=device["headers"])
    r2 = client.patch(url, headers=device["headers"])
    assert r1.status_code == r2.status_code == 200
    assert r1.json()["stopped_at"] == r2.json()["stopped_at"]


def test_cannot_upload_to_stopped_session(client, device, session):
    client.patch(f"/sessions/{session['id']}/stop", headers=device["headers"])
    r = client.post(
        f"/sessions/{session['id']}/positions",
        json={"positions": [{"ts": 1, "x": 0, "y": 0}]},
        headers=device["headers"],
    )
    assert r.status_code == 409


def test_delete_session(client, session):
    assert client.delete(f"/sessions/{session['id']}", headers=ADMIN).status_code == 204
    assert client.get(f"/sessions/{session['id']}", headers=ADMIN).status_code == 404
