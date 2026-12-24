"""Schema request/response (Pydantic v2) dùng cho Swagger và kiểm tra dữ liệu."""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class LoginRequest(BaseModel):
    username: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    full_name: str


class RoomCreate(BaseModel):
    name: str
    camera_source: str = "0"


class RoomOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    camera_source: str
    roi_json: str | None = None


class RoiUpdate(BaseModel):
    # Danh sách điểm chuẩn hóa [[x, y], ...] trong khoảng 0..1
    points: list[list[float]]


class SessionCreate(BaseModel):
    room_id: int
    subject: str
    teacher_name: str = "Giảng viên"


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    room_id: int
    subject: str
    teacher_name: str
    started_at: datetime
    ended_at: datetime | None
    status: str


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    session_id: int
    track_id: int
    behavior: str
    event_type: str
    video_t: float
    duration: float | None
    snapshot_path: str | None
    created_at: datetime


class AttentionCreate(BaseModel):
    session_id: int
    minute_index: int
    score: float
    student_count: int = 0


class AttentionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    session_id: int
    minute_index: int
    score: float
    student_count: int
    created_at: datetime


class SettingsUpdate(BaseModel):
    ear_closed: float | None = None
    yaw_away: float | None = None
    pitch_head_down: float | None = None
    sleep_seconds: float | None = None
    away_seconds: float | None = None
    talk_seconds: float | None = None
