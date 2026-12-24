"""FastAPI Backend tối thiểu cho Hệ thống giám sát lớp học AI."""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from . import auth, config, models, schemas
from .database import Base, SessionLocal, engine, get_db

# Bộ đệm khung hình mới nhất cho MJPEG Live View
_latest_jpeg: bytes | None = None


class ConnectionManager:
    def __init__(self):
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, payload: dict):
        dead = []
        for ws in self.active:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


ws_manager = ConnectionManager()


def seed_initial_data(db: Session) -> None:
    """Tạo tài khoản mẫu, phòng học mẫu và cấu hình ngưỡng mặc định nếu chưa có."""
    if not db.query(models.User).first():
        db.add_all([
            models.User(
                username="admin",
                full_name="Quản trị viên",
                password_hash=auth.hash_password("admin123"),
                role="admin",
            ),
            models.User(
                username="teacher",
                full_name="Giảng viên mẫu",
                password_hash=auth.hash_password("teacher123"),
                role="teacher",
            ),
        ])
    if not db.query(models.Room).first():
        db.add(models.Room(name="Phòng A101", camera_source="0"))
    for k, v in config.DEFAULT_SETTINGS.items():
        if not db.query(models.Setting).filter(models.Setting.key == k).first():
            db.add(models.Setting(key=k, value=str(v)))
    db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    yield


app = FastAPI(title="Classroom Monitor API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/media", StaticFiles(directory=str(config.MEDIA_DIR)), name="media")


@app.get("/api/health")
def health():
    return {"status": "ok"}


# ---------------- Auth ----------------
@app.post("/api/auth/login", response_model=schemas.TokenResponse)
def login(body: schemas.LoginRequest, db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.username == body.username).first()
    if not user or not auth.verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Sai tên đăng nhập hoặc mật khẩu")
    return schemas.TokenResponse(
        access_token=auth.create_access_token(user),
        role=user.role,
        full_name=user.full_name,
    )


# ---------------- Rooms ----------------
@app.get("/api/rooms", response_model=list[schemas.RoomOut])
def list_rooms(db: Session = Depends(get_db), _u=Depends(auth.get_current_user)):
    return db.query(models.Room).all()


@app.post("/api/rooms", response_model=schemas.RoomOut, status_code=201)
def create_room(body: schemas.RoomCreate, db: Session = Depends(get_db), _u=Depends(auth.get_current_user)):
    if db.query(models.Room).filter(models.Room.name == body.name).first():
        raise HTTPException(status_code=400, detail="Tên phòng đã tồn tại")
    room = models.Room(name=body.name, camera_source=body.camera_source)
    db.add(room)
    db.commit()
    db.refresh(room)
    return room


@app.get("/api/rooms/{room_id}/roi")
def get_room_roi(room_id: int, db: Session = Depends(get_db)):
    room = db.query(models.Room).filter(models.Room.id == room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Không tìm thấy phòng học")
    return {"room_id": room_id, "points": json.loads(room.roi_json) if room.roi_json else []}


@app.put("/api/rooms/{room_id}/roi")
def update_room_roi(room_id: int, body: schemas.RoiUpdate, db: Session = Depends(get_db), _u=Depends(auth.get_current_user)):
    room = db.query(models.Room).filter(models.Room.id == room_id).first()
    if not room:
        raise HTTPException(status_code=404, detail="Không tìm thấy phòng học")
    room.roi_json = json.dumps(body.points)
    db.commit()
    return {"room_id": room_id, "points": body.points}


# ---------------- Sessions ----------------
@app.get("/api/sessions", response_model=list[schemas.SessionOut])
def list_sessions(db: Session = Depends(get_db), _u=Depends(auth.get_current_user)):
    return db.query(models.StudySession).order_by(models.StudySession.id.desc()).all()


@app.post("/api/sessions", response_model=schemas.SessionOut, status_code=201)
def create_session(body: schemas.SessionCreate, db: Session = Depends(get_db), _u=Depends(auth.get_current_user)):
    if not db.query(models.Room).filter(models.Room.id == body.room_id).first():
        raise HTTPException(status_code=404, detail="Không tìm thấy phòng học")
    sess = models.StudySession(**body.model_dump())
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return sess


@app.post("/api/sessions/{session_id}/end", response_model=schemas.SessionOut)
def end_session(session_id: int, db: Session = Depends(get_db), _u=Depends(auth.get_current_user)):
    sess = db.query(models.StudySession).filter(models.StudySession.id == session_id).first()
    if not sess:
        raise HTTPException(status_code=404, detail="Không tìm thấy buổi học")
    sess.status = "ended"
    sess.ended_at = datetime.now()
    db.commit()
    db.refresh(sess)
    return sess


# ---------------- Events (AI Worker gửi vào) ----------------
@app.get("/api/events", response_model=list[schemas.EventOut])
def list_events(session_id: int | None = None, limit: int = 100, db: Session = Depends(get_db)):
    q = db.query(models.Event)
    if session_id is not None:
        q = q.filter(models.Event.session_id == session_id)
    return q.order_by(models.Event.id.desc()).limit(limit).all()


@app.post("/api/events", response_model=schemas.EventOut, status_code=201)
async def create_event(
    session_id: Annotated[int, Form()],
    track_id: Annotated[int, Form()],
    behavior: Annotated[str, Form()],
    event_type: Annotated[str, Form()] = "start",
    video_t: Annotated[float, Form()] = 0.0,
    duration: Annotated[float | None, Form()] = None,
    snapshot: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
):
    snap_rel: str | None = None
    if snapshot is not None:
        day_dir = config.MEDIA_DIR / datetime.now().strftime("%Y-%m-%d")
        day_dir.mkdir(parents=True, exist_ok=True)
        fname = f"s{session_id}_t{track_id}_{int(datetime.now().timestamp() * 1000)}.jpg"
        content = await snapshot.read()
        (day_dir / fname).write_bytes(content)
        snap_rel = f"/media/{day_dir.name}/{fname}"

    ev = models.Event(
        session_id=session_id,
        track_id=track_id,
        behavior=behavior,
        event_type=event_type,
        video_t=video_t,
        duration=duration,
        snapshot_path=snap_rel,
    )
    db.add(ev)
    db.commit()
    db.refresh(ev)
    await ws_manager.broadcast(jsonable_encoder(schemas.EventOut.model_validate(ev)))
    return ev


@app.websocket("/ws/events")
async def ws_events(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)


# ---------------- Attention Score ----------------
@app.get("/api/attention", response_model=list[schemas.AttentionOut])
def list_attention(session_id: int, db: Session = Depends(get_db)):
    return (
        db.query(models.AttentionLog)
        .filter(models.AttentionLog.session_id == session_id)
        .order_by(models.AttentionLog.minute_index)
        .all()
    )


@app.post("/api/attention", response_model=schemas.AttentionOut, status_code=201)
def create_attention(body: schemas.AttentionCreate, db: Session = Depends(get_db)):
    log = models.AttentionLog(**body.model_dump())
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


# ---------------- Settings ----------------
@app.get("/api/settings")
def get_settings(db: Session = Depends(get_db)) -> dict[str, float]:
    rows = db.query(models.Setting).all()
    return {r.key: float(r.value) for r in rows}


@app.put("/api/settings")
def update_settings(body: schemas.SettingsUpdate, db: Session = Depends(get_db), _u=Depends(auth.get_current_user)):
    for k, v in body.model_dump(exclude_none=True).items():
        row = db.query(models.Setting).filter(models.Setting.key == k).first()
        if row:
            row.value = str(v)
        else:
            db.add(models.Setting(key=k, value=str(v)))
    db.commit()
    return get_settings(db)


# ---------------- MJPEG Live Stream ----------------
@app.post("/api/stream/frame")
async def push_frame(request: Request):
    global _latest_jpeg
    _latest_jpeg = await request.body()
    return {"ok": True}


@app.get("/api/stream/snapshot")
def stream_snapshot():
    if not _latest_jpeg:
        raise HTTPException(status_code=404, detail="Chưa có khung hình từ camera")
    return Response(content=_latest_jpeg, media_type="image/jpeg")


@app.get("/api/stream")
async def stream_mjpeg():
    async def generator():
        while True:
            if _latest_jpeg:
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + _latest_jpeg + b"\r\n"
                )
            await asyncio.sleep(0.08)

    return StreamingResponse(generator(), media_type="multipart/x-mixed-replace; boundary=frame")
