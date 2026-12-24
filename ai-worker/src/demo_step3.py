"""Bước 3 - Demo nhận diện hành vi có logic thời gian.

Chạy:
    python demo_step3.py                 # webcam
    python demo_step3.py class01.mp4     # video trong data/videos
Phím: Q = thoát, SPACE = tạm dừng
Sự kiện được in ra màn hình và lưu vào data/outputs/events_*.jsonl
"""
import json
import sys
import time
from datetime import datetime

import cv2
import numpy as np
from ultralytics import YOLO

import config
from behavior import BehaviorEngine, Observation
from face_analyzer import FaceAnalyzer, head_box_from_keypoints

# Màu theo trạng thái (BGR): Xanh = tập trung, Vàng = quay ngang/nói chuyện, Đỏ = ngủ gật
COLORS = {
    "focused": (0, 200, 0),
    "suspect": (0, 255, 255),
    "looking_away": (0, 215, 255),
    "talking": (0, 165, 255),
    "sleeping": (0, 0, 255),
}
LABELS = {
    "focused": "Tap trung",
    "suspect": "Nghi ngo...",
    "looking_away": "QUAY NGANG",
    "talking": "NOI CHUYEN",
    "sleeping": "NGU GAT",
}


def open_source(arg):
    if arg is None:
        return cv2.VideoCapture(0), False
    if arg.isdigit():
        return cv2.VideoCapture(int(arg)), False
    path = config.VIDEOS_DIR / arg
    return cv2.VideoCapture(str(path if path.exists() else arg)), True


def put(frame, text, org, color, scale=0.55):
    cv2.putText(frame, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 4)
    cv2.putText(frame, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, 2)


def draw_person(frame, tid, o, person):
    color = COLORS[person.status]
    x1, y1, x2, y2 = map(int, o.body_box)
    cv2.rectangle(frame, (x1, y1), (x2, y2), color, 3)
    put(frame, f"ID {tid}: {LABELS[person.status]}", (x1 + 4, y1 + 22), color, 0.65)

    # Dòng phụ: số liệu + thời gian đang đếm
    if o.face_found:
        put(frame, f"EAR {o.ear:.2f} Y{o.yaw:+.0f} P{o.pitch:+.0f}", (x1 + 4, y1 + 46), (255, 255, 255))
    else:
        put(frame, "no face", (x1 + 4, y1 + 46), (255, 255, 255))
    timers = [f"{b[:5]} {tm.duration():.1f}s" for b, tm in person.timers.items() if tm.duration() > 0]
    if timers:
        put(frame, " | ".join(timers), (x1 + 4, y1 + 70), (255, 255, 255), 0.5)
    if person.baseline is None:
        put(frame, "dang lay muc chuan...", (x1 + 4, y2 - 10), (200, 200, 200), 0.5)


def main():
    source = sys.argv[1] if len(sys.argv) > 1 else None
    cap, is_file = open_source(source)
    if not cap.isOpened():
        raise SystemExit(f"Không mở được nguồn video: {source or 'webcam'}")

    out_dir = config.ROOT / "data" / "outputs"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / f"events_{datetime.now():%Y%m%d_%H%M%S}.jsonl"
    log = open(log_path, "w", encoding="utf-8")
    print(f"Ghi sự kiện vào: {log_path}")

    pose = YOLO(str(config.POSE_MODEL))
    face = FaceAnalyzer(config.FACE_MODEL)
    engine = BehaviorEngine()

    t0, prev, paused = time.monotonic(), time.time(), False
    while True:
        if not paused:
            ok, frame = cap.read()
            if not ok:
                break
            # Video: dùng thời gian trong video (để đánh giá lặp lại được); webcam: thời gian thực
            t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000 if is_file else time.monotonic() - t0

            res = pose.track(frame, persist=True, tracker="bytetrack.yaml",
                             imgsz=config.YOLO_IMGSZ, verbose=False)[0]

            observations = {}
            if res.boxes is not None and res.boxes.id is not None and res.keypoints is not None:
                boxes = res.boxes.xyxy.cpu().numpy()
                ids = res.boxes.id.int().cpu().numpy()
                kpts = res.keypoints.xy.cpu().numpy()
                kconf = res.keypoints.conf.cpu().numpy() if res.keypoints.conf is not None \
                    else np.ones(kpts.shape[:2])
                for box, tid, kp, kc in zip(boxes, ids, kpts, kconf):
                    hbox = head_box_from_keypoints(kp, kc, frame.shape, config.KPT_CONF)
                    info = face.analyze(frame, hbox)
                    hc = hs = None
                    if hbox:
                        hc = ((hbox[0] + hbox[2]) / 2, (hbox[1] + hbox[3]) / 2)
                        hs = float(hbox[2] - hbox[0])
                    observations[int(tid)] = Observation(
                        t=t, body_box=tuple(box), face_found=info.face_found,
                        ear=info.ear, yaw=info.yaw, pitch=info.pitch,
                        head_center=hc, head_size=hs)

            for ev in engine.update(t, observations):
                ev["video_t"] = round(t, 2)
                print("SU KIEN:", ev)
                log.write(json.dumps(ev, ensure_ascii=False) + "\n")
                log.flush()

            for tid, o in observations.items():
                draw_person(frame, tid, o, engine.people[tid])

            now = time.time()
            fps = 1 / max(now - prev, 1e-6)
            prev = now
            score = engine.attention_score(observations.keys())
            put(frame, f"FPS {fps:.1f}  t={t:.1f}s", (10, 28), (0, 255, 0), 0.7)
            if score is not None:
                put(frame, f"Muc tap trung lop: {score:.0f}%", (10, 56), (0, 255, 0), 0.7)
            cv2.imshow("Buoc 3 - Hanh vi (Q: thoat, SPACE: dung)", frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord(" "):
            paused = not paused

    # Kết thúc các sự kiện còn mở
    for ev in engine.update(float("inf"), {}):
        log.write(json.dumps(ev, ensure_ascii=False) + "\n")
    log.close()
    cap.release()
    face.close()
    cv2.destroyAllWindows()
    print(f"Đã lưu sự kiện: {log_path}")


if __name__ == "__main__":
    main()
