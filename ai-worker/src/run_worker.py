"""AI Worker kết nối Backend: đọc ngưỡng, gửi sự kiện + snapshot làm mờ mặt, đẩy stream MJPEG.

Chạy (sau khi đã bật Backend):
    python run_worker.py                  # webcam, mặc định session_id=1
    python run_worker.py class01.mp4 1    # video, session_id=1
"""
import sys
import time

import cv2
import numpy as np
import requests
from ultralytics import YOLO

import config
from behavior import BehaviorEngine, Observation, THRESHOLDS
from demo_step3 import draw_person, open_source, put
from face_analyzer import FaceAnalyzer, head_box_from_keypoints

API_URL = "http://127.0.0.1:8000"


def sync_config(room_id: int = 1) -> list[tuple[float, float]]:
    """Đồng bộ ngưỡng và vùng ROI từ Backend nếu Backend đang chạy."""
    roi_pts: list[tuple[float, float]] = []
    try:
        r = requests.get(f"{API_URL}/api/settings", timeout=1.0)
        if r.ok:
            s = r.json()
            config.EAR_CLOSED = s.get("ear_closed", config.EAR_CLOSED)
            config.YAW_AWAY = s.get("yaw_away", config.YAW_AWAY)
            config.PITCH_HEAD_DOWN = s.get("pitch_head_down", config.PITCH_HEAD_DOWN)
            THRESHOLDS["sleeping"] = s.get("sleep_seconds", THRESHOLDS["sleeping"])
            THRESHOLDS["looking_away"] = s.get("away_seconds", THRESHOLDS["looking_away"])
            THRESHOLDS["talking"] = s.get("talk_seconds", THRESHOLDS["talking"])
        r2 = requests.get(f"{API_URL}/api/rooms/{room_id}/roi", timeout=1.0)
        if r2.ok:
            roi_pts = [tuple(p) for p in r2.json().get("points", [])]
    except requests.RequestException:
        pass
    return roi_pts


def in_roi(box, roi_poly: np.ndarray | None) -> bool:
    if roi_poly is None or len(roi_poly) < 3:
        return True
    cx = float((box[0] + box[2]) / 2)
    cy = float((box[1] + box[3]) / 2)
    return cv2.pointPolygonTest(roi_poly, (cx, cy), False) >= 0


def blurred_snapshot(frame, body_box, head_box) -> bytes:
    """Cắt ảnh người vi phạm và làm mờ vùng mặt để bảo vệ quyền riêng tư."""
    h, w = frame.shape[:2]
    img = frame.copy()
    if head_box is not None:
        hx1, hy1, hx2, hy2 = head_box
        roi = img[max(0, hy1):min(h, hy2), max(0, hx1):min(w, hx2)]
        if roi.size > 0:
            img[max(0, hy1):min(h, hy2), max(0, hx1):min(w, hx2)] = cv2.GaussianBlur(roi, (51, 51), 0)
    x1, y1, x2, y2 = [max(0, int(v)) for v in body_box]
    crop = img[y1:min(h, y2), x1:min(w, x2)]
    if crop.size == 0:
        crop = img
    _, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 80])
    return buf.tobytes()


def send_event(session_id: int, ev: dict, snap_bytes: bytes | None):
    data = {
        "session_id": session_id,
        "track_id": ev["track_id"],
        "behavior": ev["behavior"],
        "event_type": ev["type"],
        "video_t": ev.get("video_t", 0.0),
    }
    if ev.get("duration") is not None:
        data["duration"] = ev["duration"]
    files = {"snapshot": ("snap.jpg", snap_bytes, "image/jpeg")} if snap_bytes else None
    try:
        requests.post(f"{API_URL}/api/events", data=data, files=files, timeout=2.0)
    except requests.RequestException:
        pass


def main():
    source = sys.argv[1] if len(sys.argv) > 1 else None
    session_id = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    room_id = int(sys.argv[3]) if len(sys.argv) > 3 else 1

    roi_norm = sync_config(room_id)
    cap, is_file = open_source(source)
    if not cap.isOpened():
        raise SystemExit(f"Không mở được nguồn video: {source or 'webcam'}")

    pose = YOLO(str(config.POSE_MODEL))
    face = FaceAnalyzer(config.FACE_MODEL)
    engine = BehaviorEngine()

    t0, prev = time.monotonic(), time.time()
    last_minute = -1
    last_stream = 0.0
    last_sync = prev

    while True:
        ok, frame = cap.read()
        if not ok:
            break
        now_wall = time.time()
        if now_wall - last_sync >= 5.0:
            roi_norm = sync_config(room_id)
            last_sync = now_wall

        h, w = frame.shape[:2]
        roi_poly = np.array([[int(x * w), int(y * h)] for x, y in roi_norm], dtype=np.int32) if len(roi_norm) >= 3 else None

        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000 if is_file else time.monotonic() - t0

        res = pose.track(frame, persist=True, tracker="bytetrack.yaml",
                         imgsz=config.YOLO_IMGSZ, verbose=False)[0]

        observations, head_boxes = {}, {}
        if res.boxes is not None and res.boxes.id is not None and res.keypoints is not None:
            boxes = res.boxes.xyxy.cpu().numpy()
            ids = res.boxes.id.int().cpu().numpy()
            kpts = res.keypoints.xy.cpu().numpy()
            kconf = res.keypoints.conf.cpu().numpy() if res.keypoints.conf is not None \
                else np.ones(kpts.shape[:2])
            for box, tid, kp, kc in zip(boxes, ids, kpts, kconf):
                if not in_roi(box, roi_poly):
                    continue
                tid = int(tid)
                hbox = head_box_from_keypoints(kp, kc, frame.shape, config.KPT_CONF)
                info = face.analyze(frame, hbox)
                hc = ((hbox[0] + hbox[2]) / 2, (hbox[1] + hbox[3]) / 2) if hbox else None
                hs = float(hbox[2] - hbox[0]) if hbox else None
                head_boxes[tid] = hbox
                observations[tid] = Observation(
                    t=t, body_box=tuple(box), face_found=info.face_found,
                    ear=info.ear, yaw=info.yaw, pitch=info.pitch,
                    head_center=hc, head_size=hs)

        for ev in engine.update(t, observations):
            ev["video_t"] = round(t, 2)
            snap = None
            if ev["type"] == "start" and ev["track_id"] in observations:
                snap = blurred_snapshot(frame, observations[ev["track_id"]].body_box,
                                        head_boxes.get(ev["track_id"]))
            send_event(session_id, ev, snap)
            print("SU KIEN:", ev)

        # Ghi Attention Score mỗi phút
        minute = int(t // 60)
        if minute > last_minute:
            score = engine.attention_score(observations.keys())
            if score is not None:
                last_minute = minute
                try:
                    requests.post(f"{API_URL}/api/attention", json={
                        "session_id": session_id, "minute_index": minute,
                        "score": round(score, 1), "student_count": len(observations),
                    }, timeout=1.5)
                except requests.RequestException:
                    pass

        if roi_poly is not None:
            cv2.polylines(frame, [roi_poly], True, (255, 255, 0), 2)

        for tid, o in observations.items():
            draw_person(frame, tid, o, engine.people[tid])

        now = time.time()
        fps = 1 / max(now - prev, 1e-6)
        prev = now
        put(frame, f"FPS {fps:.1f}  Session #{session_id}", (10, 28), (0, 255, 0), 0.7)

        # Đẩy frame lên Backend để web xem trực tiếp (~10 fps)
        if now - last_stream >= 0.1:
            last_stream = now
            _, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 70])
            try:
                requests.post(f"{API_URL}/api/stream/frame", data=jpg.tobytes(), timeout=0.5)
            except requests.RequestException:
                pass

        cv2.imshow("AI Worker - Nhan Q de thoat", frame)
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break

    cap.release()
    face.close()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
