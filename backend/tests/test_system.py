from tests.conftest import ADMIN


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["database"] is True


def test_metrics(client, device):
    client.get("/devices", headers=ADMIN)
    body = client.get("/metrics").text
    assert "wafindor_http_requests_total" in body
    # route templates, not raw ids
    assert 'path="/devices"' in body


def test_request_id_header(client):
    r = client.get("/health", headers={"x-request-id": "abc123"})
    assert r.headers["x-request-id"] == "abc123"


def test_ws_rejects_without_token(client):
    from starlette.websockets import WebSocketDisconnect

    try:
        with client.websocket_connect("/ws/live") as ws:
            ws.receive_text()
        raise AssertionError("should have been closed")
    except WebSocketDisconnect as e:
        assert e.code == 1008


def test_ws_receives_live_positions(client, device, session):
    sid = session["id"]
    with client.websocket_connect("/ws/live?token=test-admin-key") as ws:
        assert ws.receive_json()["type"] == "hello"
        client.post(
            f"/sessions/{sid}/positions",
            json={"positions": [{"ts": 5, "x": 1.5, "y": 2.0}]},
            headers=device["headers"],
        )
        msg = ws.receive_json()
        assert msg["type"] == "positions"
        assert msg["session_id"] == sid
        assert msg["data"][0]["x"] == 1.5


def test_ws_session_filter(client, device, session):
    with client.websocket_connect(
        f"/ws/live?token=test-admin-key&session_id={session['id']}"
    ) as ws:
        ws.receive_json()  # hello
        client.post(
            f"/sessions/{session['id']}/readings",
            json={"readings": [{"sensor": "acc", "ts": 1, "x": 0, "y": 0, "z": 9.8}]},
            headers=device["headers"],
        )
        msg = ws.receive_json()
        assert msg["type"] == "readings"
        assert msg["data"]["acc"][0] == [1, 0, 0, 9.8]
