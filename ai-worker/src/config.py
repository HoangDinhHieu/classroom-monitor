"""Cấu hình đường dẫn và ngưỡng dùng chung cho AI Worker."""
from pathlib import Path

# E:\classroom-monitor
ROOT = Path(__file__).resolve().parents[2]
MODELS_DIR = ROOT / "data" / "models"
VIDEOS_DIR = ROOT / "data" / "videos"

POSE_MODEL = MODELS_DIR / "yolov8n-pose.pt"
FACE_MODEL = MODELS_DIR / "face_landmarker.task"

# Kích thước ảnh đưa vào YOLO
YOLO_IMGSZ = 640
# Độ tin cậy tối thiểu của 1 keypoint để coi là "thấy được"
KPT_CONF = 0.5

# ---- Ngưỡng hành vi (hiệu chỉnh từ webcam ngày 21/12/2026) ----
# Quy ước dấu: quay trái -> Yaw +, quay phải -> Yaw -, cúi xuống -> Pitch +
EAR_CLOSED = 0.18          # mở ~0.30, nhắm ~0.07, cúi ghi chép ~0.24
EAR_VALID_MAX_YAW = 30     # chỉ tin EAR khi |Yaw| < 30 độ
YAW_AWAY = 30              # |Yaw| > 30 -> quay ngang
PITCH_UP = -20             # Pitch < -20 -> ngửa / nhìn lên lâu
PITCH_HEAD_DOWN = 40       # Pitch > +40 -> gục đầu (ghi chép ~ +27)

# Thời gian duy trì (giây) trước khi báo vi phạm
SLEEP_SECONDS = 5
AWAY_SECONDS = 4
TALK_SECONDS = 6

# ---- Logic thời gian ----
GAP_TOLERANCE = 0.8        # bỏ qua "khoảng ngắt" < 0.8s (nhiễu 1-2 frame) khi đếm thời gian
SUSPECT_SECONDS = 1.0      # hành vi kéo dài > 1s nhưng chưa đủ ngưỡng -> trạng thái "nghi ngờ"
BASELINE_SECONDS = 3.0     # thời gian lấy mức chuẩn riêng từng người
LOST_FACE_MEMORY = 10.0    # mất mặt: nhìn lại trạng thái mặt trong 10s gần nhất để đoán gục/quay đi
STILL_WINDOW = 3.0         # cửa sổ đo độ "bất động" (giây)
STILL_STD = 0.04           # độ lệch chuẩn vị trí đầu (chuẩn hoá theo bề rộng người) < 0.04 -> bất động
TRACK_TIMEOUT = 3.0        # không thấy 1 ID quá 3s -> xoá

# ---- Nói chuyện riêng ----
# Camera không lật gương: người quay sang TRÁI của họ -> mặt hướng về phía PHẢI ảnh -> Yaw dương
YAW_POSITIVE_FACES_IMAGE_RIGHT = True
TALK_YAW = 25              # mỗi người quay về phía người kia > 25 độ
TALK_MAX_DIST = 3.5        # khoảng cách 2 đầu < 3.5 lần kích thước đầu
