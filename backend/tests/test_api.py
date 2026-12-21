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


def test_wrong_json_types_are_400_not_500(tmp_path):
    client = TestClient(create_app(str(tmp_path / "t.db")), raise_server_exceptions=False)
    dev_body = {"name": "x", "room_id": "living", "type": "other", "rated_power": 100}
    cases = [
        ("POST", "/api/rooms", {"name": None}),
        ("POST", "/api/rooms", {"name": ["書房"]}),
        ("POST", "/api/rooms", {"name": "x", "init_temperature": ""}),
        ("POST", "/api/devices", {**dev_body, "name": None}),
        ("POST", "/api/devices", {**dev_body, "room_id": ["living"]}),
        ("POST", "/api/devices", {**dev_body, "type": ["ac"]}),
        ("POST", "/api/devices", {**dev_body, "backup_device_id": ["living-fan"]}),
        ("POST", "/api/devices", {**dev_body, "interruptible": "false"}),
        ("POST", "/api/devices", {**dev_body, "rated_power": ""}),
        ("POST", "/api/schedules", {"device_id": ["pet-feeder"], "time": "08:00", "action": "on"}),
        ("POST", "/api/schedules", {"device_id": "pet-feeder", "time": 800, "action": "on"}),
        ("PUT", "/api/modes/home", {"presets": [1]}),
        ("PUT", "/api/modes/home", {"temp_off": ""}),
        ("POST", "/api/sim/capacity", {"watts": True}),
        ("POST", "/api/sim/capacity", {"watts": ""}),
        ("POST", "/api/sim/external-load", {"watts": "2000"}),
        ("PUT", "/api/settings/capacity", {"watts": None}),
        ("POST", "/api/sim/advance", {"minutes": True}),
        ("POST", "/api/sim/environment", {"outdoor_temperature": ""}),
        ("POST", "/api/sim/environment", {"rooms": {"living": {"temperature": True}}}),
        ("POST", "/api/sim/devices/microwave/fault", {"fault": "yes"}),
    ]
    for method, path, body in cases:
        r = client.request(method, path, json=body)
        assert r.status_code == 400, (path, body, r.status_code, r.text)
        assert r.json()["message"]
    s = client.get("/api/state").json()
    assert len(s["rooms"]) == 4 and len(s["devices"]) == 11 and s["external_load"] == 0


def test_reset_clears_event_log_table(client):
    client.post("/api/devices/microwave/command", json={"action": "on"})
    db = client.app.state.service.db
    before = db.conn.execute("SELECT COUNT(*) FROM event_log").fetchone()[0]
    client.post("/api/sim/reset", json={})
    rows = db.conn.execute("SELECT code, params FROM event_log ORDER BY row_id").fetchall()
    assert before > len(rows)
    assert rows[0][0] == "RESET"                       # history before the reset is gone
    assert not any('"microwave"' in params for _, params in rows)


def test_state_returns_more_logs_on_request(client):
    for w in range(0, 3000, 10):
        client.post("/api/sim/external-load", json={"watts": w})
    assert len(client.get("/api/state").json()["logs"]) == 200
    assert len(client.get("/api/state?logs=2000").json()["logs"]) > 200
