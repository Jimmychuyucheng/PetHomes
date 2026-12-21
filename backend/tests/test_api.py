import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(str(tmp_path / "test.db")))


def dev(state, device_id):
    return next(d for d in state["devices"] if d["id"] == device_id)


def test_state_and_command(client):
    s = client.get("/api/state").json()
    assert s["usage"] == 80 and s["mode"] == "home"
    r = client.post("/api/devices/microwave/command", json={"action": "on"}).json()
    assert r["result"] == "accepted"
    assert dev(r["state"], "microwave")["status"] == "on"


def test_simulation_endpoints(client):
    client.post("/api/mode", json={"mode": "away"})
    r = client.post("/api/sim/environment", json={"rooms": {"living": {"temperature": 33}}}).json()
    assert dev(r["state"], "living-ac")["status"] == "on"
    r = client.post("/api/sim/devices/living-ac/fault", json={"fault": True}).json()
    assert dev(r["state"], "living-fan")["status"] == "on"
    r = client.post("/api/sim/external-load", json={"watts": 1000}).json()
    assert r["state"]["external_load"] == 1000
    r = client.post("/api/sim/advance", json={"minutes": 10}).json()
    assert r["state"]["sim_time"] == 730
    r = client.post("/api/sim/reset", json={}).json()
    assert r["state"]["usage"] == 80


def test_errors(client):
    assert client.post("/api/devices/nope/command", json={"action": "on"}).status_code == 404
    assert client.post("/api/mode", json={"mode": "party"}).status_code == 400
    assert client.post("/api/sim/advance", json={"minutes": 0}).status_code == 400
    assert client.delete("/api/rooms/living").status_code == 409


def test_bad_input_is_400_not_500(tmp_path):
    client = TestClient(create_app(str(tmp_path / "v.db")), raise_server_exceptions=False)
    cases = [
        ("POST", "/api/devices", {"name": "x", "room_id": "living", "type": "other", "rated_power": 100, "priority": "abc"}),
        ("POST", "/api/devices", {"name": "x", "room_id": "living", "type": "other", "rated_power": 100, "priority": 0}),
        ("POST", "/api/rooms", {"name": "x", "init_temperature": "abc"}),
        ("PUT", "/api/modes/home", {"temp_on": "abc"}),
        ("POST", "/api/sim/capacity", {"watts": 2500.5}),
        ("POST", "/api/sim/external-load", {"watts": "abc"}),
        ("POST", "/api/sim/advance", {}),
    ]
    for method, path, body in cases:
        r = client.request(method, path, json=body)
        assert r.status_code == 400, (path, body, r.status_code)
        assert r.json()["message"]


def test_reset_clears_stored_event_log(tmp_path):
    import sqlite3
    db = str(tmp_path / "log.db")
    client = TestClient(create_app(db))
    client.post("/api/sim/events/heat_wave")
    client.post("/api/sim/events/power_surge")
    for factory in (False, True):
        state = client.post("/api/sim/reset", json={"factory": factory}).json()["state"]
        stored = sqlite3.connect(db).execute("SELECT code FROM event_log ORDER BY row_id").fetchall()
        assert [c for (c,) in stored] == [l["code"] for l in reversed(state["logs"])]


def test_config_persisted(tmp_path):
    db = str(tmp_path / "p.db")
    c1 = TestClient(create_app(db))
    rid = c1.post("/api/rooms", json={"name": "書房", "name_en": "Study"}).json()["result"]
    did = c1.post("/api/devices", json={"name": "電腦", "room_id": rid, "type": "other",
                                         "rated_power": 300}).json()["result"]
    c1.put("/api/settings/capacity", json={"watts": 5000})
    c2 = TestClient(create_app(db))
    s = c2.get("/api/state").json()
    assert any(r["id"] == rid for r in s["rooms"])
    assert any(d["id"] == did for d in s["devices"])
    assert s["capacity"] == 5000
    # factory reset restores default configuration
    s = c2.post("/api/sim/reset", json={"factory": True}).json()["state"]
    assert not any(r["id"] == rid for r in s["rooms"])
    assert s["capacity"] == 3500
