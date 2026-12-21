"""Bước 3 - Logic thời gian: biến số liệu từng frame thành HÀNH VI ổn định.

Ý tưởng chống báo động giả:
  1. Mỗi người có MỨC CHUẨN riêng (baseline) -> so độ lệch thay vì giá trị tuyệt đối.
  2. Tín hiệu tức thời (mắt nhắm, gục, quay ngang...) chỉ là "ứng viên".
  3. Ứng viên phải DUY TRÌ liên tục vượt ngưỡng thời gian mới thành VI PHẠM
     (khoảng ngắt < GAP_TOLERANCE do nhiễu vẫn được tính là liên tục).
  4. Gục đầu / mất mặt chỉ tính ngủ khi đầu gần như BẤT ĐỘNG (cúi ghi chép thì đầu có dao động).

Trạng thái mỗi người: focused -> suspect -> violation (sleeping/looking_away/talking) -> focused
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np

import config

BEHAVIORS = ("sleeping", "talking", "looking_away")      # thứ tự ưu tiên hiển thị
THRESHOLDS = {
    "sleeping": config.SLEEP_SECONDS,
    "looking_away": config.AWAY_SECONDS,
    "talking": config.TALK_SECONDS,
}


@dataclass
class Observation:
    """Số liệu của 1 người tại 1 frame."""
    t: float                                   # thời điểm (giây)
    body_box: tuple[float, float, float, float]
    face_found: bool
    ear: float | None = None
    yaw: float | None = None
    pitch: float | None = None
    head_center: tuple[float, float] | None = None
    head_size: float | None = None


@dataclass
class Timer:
    """Đếm thời gian 1 điều kiện duy trì liên tục, chịu được khoảng ngắt ngắn."""
    since: float | None = None
    last_true: float | None = None

    def update(self, active: bool, t: float, gap: float) -> None:
        if active:
            if self.since is None or (self.last_true is not None and t - self.last_true > gap):
                self.since = t
            self.last_true = t
        elif self.last_true is not None and t - self.last_true > gap:
            self.since = self.last_true = None

    def duration(self) -> float:
        if self.since is None or self.last_true is None:
            return 0.0
        return self.last_true - self.since


@dataclass
class PersonState:
    track_id: int
    history: deque = field(default_factory=lambda: deque(maxlen=600))
    base_samples: list = field(default_factory=list)
    baseline: dict | None = None
    first_seen: float | None = None
    last_seen: float = 0.0
    last_face: Observation | None = None
    timers: dict = field(default_factory=lambda: {b: Timer() for b in BEHAVIORS})
    active: dict = field(default_factory=dict)          # behavior -> event đang diễn ra
    signals: dict = field(default_factory=dict)
    status: str = "focused"

    # ---------- mức chuẩn ----------
    def update_baseline(self, o: Observation) -> None:
        if self.baseline is not None or not o.face_found:
            return
        if abs(o.yaw) < 25 and (o.ear is None or o.ear > config.EAR_CLOSED):
            self.base_samples.append((o.yaw, o.pitch, o.ear if o.ear is not None else 0.3))
        if o.t - self.first_seen >= config.BASELINE_SECONDS and len(self.base_samples) >= 5:
            arr = np.array(self.base_samples)
            self.baseline = {"yaw": float(np.median(arr[:, 0])),
                             "pitch": float(np.median(arr[:, 1])),
                             "ear": float(np.median(arr[:, 2]))}

    def base(self) -> dict:
        return self.baseline or {"yaw": 0.0, "pitch": 0.0, "ear": 0.30}

    # ---------- độ bất động ----------
    def is_still(self, t: float) -> bool:
        pts = [(o.body_box, o.t) for o in self.history if t - o.t <= config.STILL_WINDOW]
        if len(pts) < 5 or t - pts[0][1] < config.STILL_WINDOW * 0.6:
            return False
        tops = []
        for (x1, y1, x2, _), _ in pts:
            w = max(x2 - x1, 1.0)
            tops.append(((x1 + x2) / 2 / w, y1 / w))
        return float(np.std(np.array(tops), axis=0).max()) < config.STILL_STD

    # ---------- tín hiệu tức thời ----------
    def compute_signals(self, o: Observation) -> dict:
        b = self.base()
        s = {"eyes_closed": False, "head_down": False, "away": False,
             "no_face": not o.face_found, "yaw_rel": None, "talking": False}

        if o.face_found:
            yaw_rel = o.yaw - b["yaw"]
            pitch_rel = o.pitch - b["pitch"]
            s["yaw_rel"] = yaw_rel
            ear_thr = min(config.EAR_CLOSED, 0.6 * b["ear"])
            if o.ear is not None and abs(yaw_rel) < config.EAR_VALID_MAX_YAW:
                s["eyes_closed"] = o.ear < ear_thr
            s["head_down"] = pitch_rel > config.PITCH_HEAD_DOWN
            s["away"] = abs(yaw_rel) > config.YAW_AWAY or pitch_rel < config.PITCH_UP
        else:
            # Mất mặt: xem trước đó đang làm gì
            lf = self.last_face
            if lf is not None and o.t - lf.t <= config.LOST_FACE_MEMORY \
                    and abs(lf.yaw - b["yaw"]) > config.YAW_AWAY * 0.8:
                s["away"] = True          # đang quay ngang rồi mất mặt -> quay hẳn đi
            else:
                s["head_down"] = True     # còn lại: gục xuống / cúi mất mặt
        return s


class BehaviorEngine:
    def __init__(self):
        self.people: dict[int, PersonState] = {}

    def update(self, t: float, observations: dict[int, Observation]) -> list[dict]:
        """Cập nhật 1 frame. Trả về danh sách sự kiện (start/end) phát sinh."""
        events: list[dict] = []

        # 1) Cập nhật từng người + tín hiệu tức thời
        for tid, o in observations.items():
            p = self.people.get(tid)
            if p is None:
                p = self.people[tid] = PersonState(tid, first_seen=t)
            p.history.append(o)
            p.last_seen = t
            p.update_baseline(o)
            p.signals = p.compute_signals(o)
            if o.face_found:
                p.last_face = o

        # 2) Nói chuyện riêng: xét từng cặp người kề nhau
        self._detect_talking(observations)

        # 3) Logic thời gian -> vi phạm
        for tid in observations:
            p = self.people[tid]
            s = p.signals
            candidates = {
                "sleeping": s["eyes_closed"] or (s["head_down"] and p.is_still(t)),
                "talking": s["talking"],
                "looking_away": s["away"] and not s["talking"],
            }
            for beh, active in candidates.items():
                timer = p.timers[beh]
                timer.update(active, t, config.GAP_TOLERANCE)
                if beh not in p.active and timer.duration() >= THRESHOLDS[beh]:
                    p.active[beh] = {"track_id": tid, "behavior": beh, "start_t": round(timer.since, 2)}
                    events.append({"type": "start", **p.active[beh]})
                elif beh in p.active and timer.since is None:
                    events.append(self._end_event(p, beh, t))
            p.status = self._status(p)

        # 4) Xoá ID đã biến mất
        for tid in [k for k, p in self.people.items() if t - p.last_seen > config.TRACK_TIMEOUT]:
            p = self.people.pop(tid)
            for beh in list(p.active):
                events.append(self._end_event(p, beh, p.last_seen))
        return events

    def attention_score(self, track_ids) -> float | None:
        ids = [i for i in track_ids if i in self.people]
        if not ids:
            return None
        ok = sum(1 for i in ids if self.people[i].status in ("focused", "suspect"))
        return 100.0 * ok / len(ids)

    # ---------- hàm phụ ----------
    def _detect_talking(self, observations: dict[int, Observation]) -> None:
        sign = 1 if config.YAW_POSITIVE_FACES_IMAGE_RIGHT else -1
        faces = [(tid, o) for tid, o in observations.items()
                 if o.face_found and o.head_center is not None and o.head_size]
        faces.sort(key=lambda x: x[1].head_center[0])            # trái -> phải theo ảnh
        for i in range(len(faces)):
            for j in range(i + 1, len(faces)):
                (ta, a), (tb, b) = faces[i], faces[j]
                size = (a.head_size + b.head_size) / 2
                dx = b.head_center[0] - a.head_center[0]
                dy = abs(b.head_center[1] - a.head_center[1])
                if dx > config.TALK_MAX_DIST * size or dy > size:
                    continue
                ya = self.people[ta].signals["yaw_rel"] * sign    # >0: nhìn sang phải ảnh
                yb = self.people[tb].signals["yaw_rel"] * sign
                if ya > config.TALK_YAW and yb < -config.TALK_YAW:  # 2 người quay vào nhau
                    self.people[ta].signals["talking"] = True
                    self.people[tb].signals["talking"] = True

    @staticmethod
    def _end_event(p: PersonState, beh: str, t: float) -> dict:
        ev = p.active.pop(beh)
        end_t = p.timers[beh].last_true or t
        return {"type": "end", **ev, "end_t": round(end_t, 2),
                "duration": round(end_t - ev["start_t"], 2)}

    @staticmethod
    def _status(p: PersonState) -> str:
        for beh in BEHAVIORS:
            if beh in p.active:
                return beh
        if any(tm.duration() >= config.SUSPECT_SECONDS for tm in p.timers.values()):
            return "suspect"
        return "focused"
