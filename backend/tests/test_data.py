import pytest

from tests.conftest import ADMIN
from tests.synthetic import walk_readings


def _readings(n, sensor="acc", t0=1_700_000_000_000):
    return [{"sensor": sensor, "ts": t0 + i * 20, "x": 0.1, "y": 9.8, "z": 0.2} for i in range(n)]


def test_upload_readings(client, device, session):
    url = f"/sessions/{session['id']}/readings"
    r = client.post(url, json={"readings": _readings(100)}, headers=device["headers"])
    assert r.status_code == 201
    assert r.json() == {"received": 100, "inserted": 100}

    got = client.get(url, params={"sensor": "acc", "limit": 10}, headers=ADMIN).json()
    assert len(got) == 10
    assert got[0]["ts"] < got[1]["ts"]


def test_reupload_is_idempotent(client, device, session):
    """the app retries failed uploads, a batch that arrives twice is stored once"""
    url = f"/sessions/{session['id']}/readings"
    batch = {"readings": _readings(50)}
    client.post(url, json=batch, headers=device["headers"])
    r = client.post(url, json=batch, headers=device["headers"])
    assert r.json() == {"received": 50, "inserted": 0}
    assert client.get(f"/sessions/{session['id']}", headers=ADMIN).json()["reading_count"] == 50


def test_readings_after_ts(client, device, session):
    url = f"/sessions/{session['id']}/readings"
    rows = _readings(10)
    client.post(url, json={"readings": rows}, headers=device["headers"])
    got = client.get(url, params={"after_ts": rows[4]["ts"]}, headers=ADMIN).json()
    assert len(got) == 5


def test_bad_sensor_type(client, device, session):
    bad = _readings(1)
    bad[0]["sensor"] = "baro"
    r = client.post(
        f"/sessions/{session['id']}/readings", json={"readings": bad}, headers=device["headers"]
    )
    assert r.status_code == 422


def test_empty_batch_rejected(client, device, session):
    r = client.post(
        f"/sessions/{session['id']}/readings", json={"readings": []}, headers=device["headers"]
    )
    assert r.status_code == 422


def test_batch_too_large(client, device, session):
    r = client.post(
        f"/sessions/{session['id']}/readings",
        json={"readings": _readings(5001)},
        headers=device["headers"],
    )
    assert r.status_code == 413


def test_steps_update_session_totals(client, device, session):
    sid = session["id"]
    steps = [
        {"index": i, "ts": 1000 + i * 500, "length_m": 0.7, "heading_rad": 0} for i in range(10)
    ]
    r = client.post(f"/sessions/{sid}/steps", json={"steps": steps}, headers=device["headers"])
    assert r.json()["inserted"] == 10
    s = client.get(f"/sessions/{sid}", headers=ADMIN).json()
    assert s["step_count"] == 10
    assert s["distance_m"] == pytest.approx(7.0)
    assert len(client.get(f"/sessions/{sid}/steps", headers=ADMIN).json()) == 10


def test_trajectory(client, device, session):
    sid = session["id"]
    # 10 points, 1 m apart, 1 s apart -> 9 m at 1 m/s
    pts = [{"ts": 1000 + i * 1000, "x": 0, "y": float(i)} for i in range(10)]
    client.post(f"/sessions/{sid}/positions", json={"positions": pts}, headers=device["headers"])
    traj = client.get(f"/sessions/{sid}/trajectory", headers=ADMIN).json()
    assert len(traj["points"]) == 10
    assert traj["distance_m"] == pytest.approx(9.0)
    assert traj["points"][-1]["t"] == pytest.approx(9.0)
    assert traj["points"][-1]["speed"] == pytest.approx(1.0)
    assert traj["bounds"]["max_y"] == 9.0


def test_trajectory_empty(client, session):
    traj = client.get(f"/sessions/{session['id']}/trajectory", headers=ADMIN).json()
    assert traj["points"] == []


def test_position_nan_rejected(client, device, session):
    r = client.post(
        f"/sessions/{session['id']}/positions",
        content='{"positions": [{"ts": 1, "x": NaN, "y": 0}]}',
        headers={**device["headers"], "content-type": "application/json"},
    )
    assert r.status_code == 422


def test_process_session_runs_pdr(client, device, session):
    sid = session["id"]
    readings = walk_readings(steps=20, heading_deg=90)  # walk east
    url = f"/sessions/{sid}/readings"
    for i in range(0, len(readings), 2000):
        client.post(url, json={"readings": readings[i : i + 2000]}, headers=device["headers"])

    r = client.post(f"/sessions/{sid}/process", headers=ADMIN)
    assert r.status_code == 200
    assert r.json()["steps"] == 20

    traj = client.get(f"/sessions/{sid}/trajectory", headers=ADMIN).json()
    end = traj["points"][-1]
    assert end["x"] > 8  # moved east
    assert abs(end["y"]) < 0.25 * end["x"]
    stored = client.get(f"/sessions/{sid}", headers=ADMIN).json()["distance_m"]
    assert stored == pytest.approx(r.json()["distance_m"], abs=0.01)


def test_process_without_readings(client, session):
    assert client.post(f"/sessions/{session['id']}/process", headers=ADMIN).status_code == 400


def test_stats(client, device, session):
    sid = session["id"]
    client.post(
        f"/sessions/{sid}/readings", json={"readings": _readings(30)}, headers=device["headers"]
    )
    o = client.get("/stats/overview", headers=ADMIN).json()
    assert o["devices"] == 1
    assert o["active_sessions"] == 1
    assert o["readings"] == 30

    d = client.get(f"/stats/devices/{device['id']}", headers=ADMIN).json()
    assert d["sessions"] == 1
    assert d["readings"] == 30
    assert client.get("/stats/devices/42", headers=ADMIN).status_code == 404
