"""Bước 2 - Demo lõi AI: phát hiện người + theo dõi ID + EAR + góc đầu.

Chạy:
    python demo_step2.py                 # webcam
    python demo_step2.py class01.mp4     # video trong data/videos
Phím: Q = thoát, SPACE = tạm dừng
"""
import sys
import time

import cv2
import numpy as np
from ultralytics import YOLO

import config
from face_analyzer import FaceAnalyzer, head_box_from_keypoints


def open_source(arg: str | None):
    if arg is None:
        return cv2.VideoCapture(0)
    if arg.isdigit():
        return cv2.VideoCapture(int(arg))
    path = config.VIDEOS_DIR / arg
    return cv2.VideoCapture(str(path if path.exists() else arg))


def draw_info(frame, box, track_id, info):
    x1, y1, x2, y2 = map(int, box)
    cv2.rectangle(frame, (x1, y1), (x2, y2), (255, 160, 0), 2)

    lines = [f"ID {track_id}"]
    if info.face_found:
        lines.append(f"EAR {info.ear:.2f}")
        if info.yaw is not None:
            lines.append(f"Y{info.yaw:+.0f} P{info.pitch:+.0f} R{info.roll:+.0f}")
    else:
        lines.append("no face")

    for i, text in enumerate(lines):
        y = y1 + 22 + i * 22
        cv2.putText(frame, text, (x1 + 4, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4)
        cv2.putText(frame, text, (x1 + 4, y), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

    if info.head_box:
        hx1, hy1, hx2, hy2 = info.head_box
        color = (0, 255, 0) if info.face_found else (0, 0, 255)
        cv2.rectangle(frame, (hx1, hy1), (hx2, hy2), color, 1)


def main():
    source = sys.argv[1] if len(sys.argv) > 1 else None
    cap = open_source(source)
    if not cap.isOpened():
        raise SystemExit(f"Không mở được nguồn video: {source or 'webcam'}")

    pose = YOLO(str(config.POSE_MODEL))
    face = FaceAnalyzer(config.FACE_MODEL)

    prev, paused = time.time(), False
    while True:
        if not paused:
            ok, frame = cap.read()
            if not ok:
                break

            res = pose.track(frame, persist=True, tracker="bytetrack.yaml",
                             imgsz=config.YOLO_IMGSZ, verbose=False)[0]

            if res.boxes is not None and res.boxes.id is not None and res.keypoints is not None:
                boxes = res.boxes.xyxy.cpu().numpy()
                ids = res.boxes.id.int().cpu().numpy()
                kpts = res.keypoints.xy.cpu().numpy()
                kconf = res.keypoints.conf.cpu().numpy() if res.keypoints.conf is not None \
                    else np.ones(kpts.shape[:2])

                for box, tid, kp, kc in zip(boxes, ids, kpts, kconf):
                    hbox = head_box_from_keypoints(kp, kc, frame.shape, config.KPT_CONF)
                    info = face.analyze(frame, hbox)
                    draw_info(frame, box, int(tid), info)

            now = time.time()
            fps = 1 / max(now - prev, 1e-6)
            prev = now
            cv2.putText(frame, f"FPS: {fps:.1f}", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
            cv2.imshow("Buoc 2 - EAR & Head Pose (Q: thoat, SPACE: dung)", frame)

        key = cv2.waitKey(1) & 0xFF
        if key == ord("q"):
            break
        if key == ord(" "):
            paused = not paused

    cap.release()
    face.close()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
