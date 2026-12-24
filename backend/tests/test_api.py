"""Kiểm thử Backend API bằng FastAPI TestClient."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

# Dùng DB riêng cho test để không ảnh hưởng DB thật
TEST_DB = ROOT / "data" / "test_classroom.db"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"

from fastapi.testclient import TestClient  # noqa: E402
from backend.app.database import engine  # noqa: E402
from backend.app.main import app  # noqa: E402


def _clean_test_db():
    engine.dispose()
    if TEST_DB.exists():
        TEST_DB.unlink()


def test_full_api_flow():
    _clean_test_db()
    with TestClient(app) as client:
        # 1. Health
        assert client.get("/api/health").json() == {"status": "ok"}

        # 2. Login sai & đúng
        bad = client.post("/api/auth/login", json={"username": "teacher", "password": "wrong"})
        assert bad.status_code == 401
        ok = client.post("/api/auth/login", json={"username": "teacher", "password": "teacher123"})
        assert ok.status_code == 200
        token = ok.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        # 3. Rooms
        rooms = client.get("/api/rooms", headers=headers).json()
        assert len(rooms) >= 1
        r = client.post("/api/rooms", json={"name": "Phòng B202", "camera_source": "0"}, headers=headers)
        assert r.status_code == 201
        room_id = r.json()["id"]

        # 4. Sessions
        s = client.post("/api/sessions", json={"room_id": room_id, "subject": "CNPM"}, headers=headers)
        assert s.status_code == 201
        sid = s.json()["id"]

        # 5. Events + snapshot upload
        ev = client.post(
            "/api/events",
            data={"session_id": sid, "track_id": 1, "behavior": "sleeping", "event_type": "start", "video_t": 12.5},
            files={"snapshot": ("snap.jpg", b"fake-jpeg-bytes", "image/jpeg")},
        )
        assert ev.status_code == 201
        assert ev.json()["snapshot_path"].startswith("/media/")

        events = client.get(f"/api/events?session_id={sid}").json()
        assert len(events) == 1 and events[0]["behavior"] == "sleeping"

        # 6. Attention score
        att = client.post("/api/attention", json={"session_id": sid, "minute_index": 0, "score": 85.0, "student_count": 5})
        assert att.status_code == 201
        assert len(client.get(f"/api/attention?session_id={sid}").json()) == 1

        # 7. Settings & ROI & WebSocket
        assert "sleep_seconds" in client.get("/api/settings").json()
        upd = client.put("/api/settings", json={"sleep_seconds": 6.0}, headers=headers)
        assert upd.status_code == 200 and upd.json()["sleep_seconds"] == 6.0

        roi = client.put(f"/api/rooms/{room_id}/roi", json={"points": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9]]}, headers=headers)
        assert roi.status_code == 200 and len(roi.json()["points"]) == 3

        with client.websocket_connect("/ws/events") as ws:
            ev2 = client.post("/api/events", data={"session_id": sid, "track_id": 2, "behavior": "talking", "event_type": "start"})
            assert ev2.status_code == 201
            msg = ws.receive_json()
            assert msg["behavior"] == "talking" and msg["track_id"] == 2

        # 8. End session
        end = client.post(f"/api/sessions/{sid}/end", headers=headers)
        assert end.status_code == 200 and end.json()["status"] == "ended"
    _clean_test_db()
