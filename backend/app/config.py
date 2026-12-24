"""Cấu hình Backend: đường dẫn SQLite, thư mục lưu snapshot, JWT."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # E:\classroom-monitor
DATA_DIR = ROOT / "data"
MEDIA_DIR = ROOT / "media"
DB_PATH = DATA_DIR / "classroom.db"

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DB_PATH.as_posix()}")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-classroom-monitor-change-in-prod")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 12

# Ngưỡng AI mặc định (đồng bộ với ai-worker/src/config.py)
DEFAULT_SETTINGS = {
    "ear_closed": 0.18,
    "yaw_away": 30.0,
    "pitch_head_down": 40.0,
    "sleep_seconds": 5.0,
    "away_seconds": 4.0,
    "talk_seconds": 6.0,
}
