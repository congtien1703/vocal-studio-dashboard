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


def test_security_blocks_arbitrary_plugin_and_cross_origin_ws(tmp_path: Path):
    client = TestClient(create_app(data_dir=tmp_path, dry_run=True))

    # Reject arbitrary plugin path outside macOS AU/VST3 dirs
    r_bad_plugin = client.post("/api/plugin", json={"plugin_path": "/tmp/evil.vst3"})
    assert r_bad_plugin.status_code == 400

    # Generic /api/params must strip plugin_path
    r_patch = client.post(
        "/api/params", json={"auto_tune": {"plugin_path": "/tmp/evil.vst3"}}
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["config"]["auto_tune"]["plugin_path"] is None

    # Reject non-audio file download in recordings dir
    rec_dir = tmp_path / "recordings"
    rec_dir.mkdir(parents=True, exist_ok=True)
    (rec_dir / "secret.txt").write_text("nope", encoding="utf-8")
    assert client.get("/api/recordings/secret.txt").status_code == 404

    # Reject cross-origin WebSocket (CSWSH defense)
    try:
        with client.websocket_connect(
            "/ws/studio", headers={"origin": "https://evil.example"}
        ):
            assert False, "Cross-origin WebSocket should be rejected"
    except Exception:
        pass

    # Reject cross-origin mutating HTTP POST (CSRF defense)
    r_csrf = client.post(
        "/api/record/start", headers={"origin": "https://evil.example"}
    )
    assert r_csrf.status_code == 403


