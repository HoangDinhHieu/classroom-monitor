import time
import cv2
from pathlib import Path
from ultralytics import YOLO

# Thư mục gốc dự án: E:\classroom-monitor (lùi 2 cấp từ ai-worker\src)
ROOT = Path(__file__).resolve().parents[2]

# Tải model từ data\models
model = YOLO(str(ROOT / "data" / "models" / "yolov8n-pose.pt"))

cap = cv2.VideoCapture(0)          # 0 = webcam laptop
if not cap.isOpened():
    raise SystemExit("Không mở được webcam!")

prev = time.time()
while True:
    ok, frame = cap.read()
    if not ok:
        break

    # Phát hiện người + khung xương, kèm theo dõi ID (ByteTrack)
    results = model.track(frame, persist=True, tracker="bytetrack.yaml",
                          imgsz=640, verbose=False)
    annotated = results[0].plot()

    # Tính FPS
    now = time.time()
    fps = 1 / (now - prev)
    prev = now
    cv2.putText(annotated, f"FPS: {fps:.1f}", (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

    cv2.imshow("Test YOLO Pose - nhan Q de thoat", annotated)
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

cap.release()
cv2.destroyAllWindows()