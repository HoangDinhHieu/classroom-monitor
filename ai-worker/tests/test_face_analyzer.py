import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from face_analyzer import eye_aspect_ratio, rotation_to_euler  # noqa: E402


def test_ear_open_eye_is_larger_than_closed_eye():
    open_eye = np.array([[0, 0], [3, -2], [7, -2], [10, 0], [7, 2], [3, 2]], dtype=float)
    closed_eye = np.array([[0, 0], [3, -0.3], [7, -0.3], [10, 0], [7, 0.3], [3, 0.3]], dtype=float)
    assert eye_aspect_ratio(open_eye) > 0.3
    assert eye_aspect_ratio(closed_eye) < 0.1


def test_identity_rotation_is_zero_angles():
    yaw, pitch, roll = rotation_to_euler(np.eye(3))
    assert abs(yaw) < 1e-6 and abs(pitch) < 1e-6 and abs(roll) < 1e-6


def test_yaw_rotation_30_degrees():
    a = np.radians(30)
    r = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    yaw, _, _ = rotation_to_euler(r)
    assert abs(yaw - 30) < 1e-3
