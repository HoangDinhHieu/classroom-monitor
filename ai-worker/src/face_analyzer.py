"""Phân tích khuôn mặt cho từng người: độ mở mắt (EAR) và góc đầu (Yaw/Pitch/Roll).

Luồng xử lý:
  keypoints YOLO-Pose  ->  cắt vùng đầu  ->  MediaPipe FaceLandmarker (478 điểm)
  ->  EAR (mắt)  +  ma trận biến đổi khuôn mặt -> góc Euler (đầu)
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions
from mediapipe.tasks.python import vision

# Chỉ số landmark MediaPipe cho 6 điểm mỗi mắt: [góc ngoài, trên1, trên2, góc trong, dưới2, dưới1]
LEFT_EYE = [33, 160, 158, 133, 153, 144]
RIGHT_EYE = [362, 385, 387, 263, 373, 380]

# Keypoint COCO của YOLO-Pose
NOSE, L_EYE, R_EYE, L_EAR, R_EAR, L_SHOULDER, R_SHOULDER = 0, 1, 2, 3, 4, 5, 6


@dataclass
class FaceInfo:
    face_found: bool
    ear: float | None = None      # Eye Aspect Ratio trung bình 2 mắt
    yaw: float | None = None      # quay trái/phải (độ)
    pitch: float | None = None    # cúi/ngửa (độ)
    roll: float | None = None     # nghiêng đầu (độ)
    head_box: tuple[int, int, int, int] | None = None  # x1,y1,x2,y2 trên frame gốc


def eye_aspect_ratio(pts: np.ndarray) -> float:
    """EAR = (|p2-p6| + |p3-p5|) / (2 * |p1-p4|). Mắt mở ~0.25-0.35, nhắm < 0.2."""
    p1, p2, p3, p4, p5, p6 = pts
    vertical = np.linalg.norm(p2 - p6) + np.linalg.norm(p3 - p5)
    horizontal = 2.0 * np.linalg.norm(p1 - p4)
    return float(vertical / horizontal) if horizontal > 1e-6 else 0.0


def rotation_to_euler(r: np.ndarray) -> tuple[float, float, float]:
    """Ma trận xoay 3x3 -> (yaw, pitch, roll) theo độ."""
    sy = math.hypot(r[0, 0], r[1, 0])
    if sy > 1e-6:
        pitch = math.atan2(r[2, 1], r[2, 2])
        yaw = math.atan2(-r[2, 0], sy)
        roll = math.atan2(r[1, 0], r[0, 0])
    else:  # trường hợp suy biến
        pitch = math.atan2(-r[1, 2], r[1, 1])
        yaw = math.atan2(-r[2, 0], sy)
        roll = 0.0
    return math.degrees(yaw), math.degrees(pitch), math.degrees(roll)


def head_box_from_keypoints(kpts: np.ndarray, conf: np.ndarray, frame_shape,
                            kpt_conf: float = 0.5) -> tuple[int, int, int, int] | None:
    """Ước lượng hộp vùng đầu từ các keypoint mũi/mắt/tai/vai."""
    h, w = frame_shape[:2]
    head_ids = [NOSE, L_EYE, R_EYE, L_EAR, R_EAR]
    visible = [i for i in head_ids if conf[i] >= kpt_conf]
    if len(visible) < 2:
        return None

    pts = kpts[visible]
    cx, cy = pts.mean(axis=0)

    # Kích thước đầu: lấy theo khoảng cách 2 tai / 2 mắt, hoặc 0.6 bề rộng vai
    size = float(np.ptp(pts[:, 0])) * 2.2
    if conf[L_SHOULDER] >= kpt_conf and conf[R_SHOULDER] >= kpt_conf:
        shoulder_w = float(np.linalg.norm(kpts[L_SHOULDER] - kpts[R_SHOULDER]))
        size = max(size, shoulder_w * 0.7)
    size = max(size, 40.0)

    half = size / 2
    x1, y1 = int(max(0, cx - half)), int(max(0, cy - half * 1.1))
    x2, y2 = int(min(w, cx + half)), int(min(h, cy + half * 0.9))
    if x2 - x1 < 20 or y2 - y1 < 20:
        return None
    return x1, y1, x2, y2


class FaceAnalyzer:
    def __init__(self, model_path: str, min_conf: float = 0.4):
        options = vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.IMAGE,
            num_faces=1,
            min_face_detection_confidence=min_conf,
            min_face_presence_confidence=min_conf,
            output_facial_transformation_matrixes=True,
        )
        self.landmarker = vision.FaceLandmarker.create_from_options(options)

    def analyze(self, frame_bgr: np.ndarray, head_box) -> FaceInfo:
        if head_box is None:
            return FaceInfo(face_found=False)

        x1, y1, x2, y2 = head_box
        crop = frame_bgr[y1:y2, x1:x2]
        # Mặt trong lớp học thường nhỏ -> phóng to để MediaPipe nhận tốt hơn
        scale = 256 / max(crop.shape[:2])
        if scale > 1:
            crop = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_LINEAR)

        rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        result = self.landmarker.detect(image)

        if not result.face_landmarks:
            return FaceInfo(face_found=False, head_box=head_box)

        ch, cw = crop.shape[:2]
        lm = result.face_landmarks[0]
        pts = np.array([[p.x * cw, p.y * ch] for p in lm], dtype=np.float32)
        ear = (eye_aspect_ratio(pts[LEFT_EYE]) + eye_aspect_ratio(pts[RIGHT_EYE])) / 2

        yaw = pitch = roll = None
        if result.facial_transformation_matrixes:
            m = np.array(result.facial_transformation_matrixes[0])
            yaw, pitch, roll = rotation_to_euler(m[:3, :3])

        return FaceInfo(True, ear, yaw, pitch, roll, head_box)

    def close(self):
        self.landmarker.close()
