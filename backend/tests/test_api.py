from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def test_state_and_mode_switch_roundtrip(tmp_path: Path):
    client = TestClient(create_app(data_dir=tmp_path, dry_run=True))
    r = client.get("/api/state")
    assert r.status_code == 200
    assert r.json()["active_mode"] == "hat_live"

    r2 = client.post("/api/mode/podcast")
    assert r2.status_code == 200
    assert r2.json()["config"]["auto_tune"]["enabled"] is False


def test_websocket_receives_telemetry_and_applies_patch(tmp_path: Path):
    client = TestClient(create_app(data_dir=tmp_path, dry_run=True))
    with client.websocket_connect("/ws/studio") as ws:
        ws.send_json({"type": "patch", "payload": {"talk_mode": True}})
        msg = ws.receive_json()
        assert msg["type"] == "telemetry"
        assert "vocal_vu" in msg["payload"]
        assert "clock_sec" in msg["payload"]


def test_invalid_bpm_patch_returns_400_and_keeps_websocket_alive(tmp_path: Path):
    client = TestClient(create_app(data_dir=tmp_path, dry_run=True))
    bad = client.post("/api/params", json={"bpm": None})
    assert bad.status_code == 400

    with client.websocket_connect("/ws/studio") as ws:
        ws.send_json({"type": "patch", "payload": {"bpm": None}})
        ws.send_json({"type": "patch", "payload": {"bpm": 128}})
        msg = ws.receive_json()
        assert msg["type"] == "telemetry"

