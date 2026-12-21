"""Kiểm thử logic thời gian bằng dữ liệu giả (không cần camera)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from behavior import BehaviorEngine, Observation  # noqa: E402

FPS = 10
BOX = (100.0, 100.0, 300.0, 500.0)


def obs(t, ear=0.30, yaw=0.0, pitch=0.0, face=True, box=BOX, hc=(200.0, 150.0), hs=80.0):
    return Observation(t=t, body_box=box, face_found=face,
                       ear=ear if face else None, yaw=yaw if face else None,
                       pitch=pitch if face else None, head_center=hc, head_size=hs)


def run(engine, start, seconds, tid=1, **kw):
    events = []
    for i in range(int(seconds * FPS)):
        t = start + i / FPS
        events += engine.update(t, {tid: obs(t, **kw)})
    return events, start + seconds


def warmup(engine, tid=1):
    """4s nhìn thẳng để lấy mức chuẩn."""
    return run(engine, 0.0, 4, tid=tid)[1]


def started(events, behavior):
    return [e for e in events if e["type"] == "start" and e["behavior"] == behavior]


def test_closed_eyes_6s_is_sleeping():
    e = BehaviorEngine()
    t = warmup(e)
    ev, _ = run(e, t, 6, ear=0.07)
    assert len(started(ev, "sleeping")) == 1


def test_blink_or_short_close_is_not_sleeping():
    e = BehaviorEngine()
    t = warmup(e)
    ev, _ = run(e, t, 3, ear=0.07)          # nhắm 3s < 5s
    assert not started(ev, "sleeping")


def test_note_taking_is_not_sleeping():
    """Cúi ghi chép: Pitch +27, EAR 0.24 -> không phải ngủ."""
    e = BehaviorEngine()
    t = warmup(e)
    ev, _ = run(e, t, 10, ear=0.24, pitch=27)
    assert not ev


def test_head_down_still_no_face_is_sleeping():
    e = BehaviorEngine()
    t = warmup(e)
    ev, _ = run(e, t, 8, face=False)        # gục xuống, mất mặt, bất động
    assert len(started(ev, "sleeping")) == 1


def test_quick_turn_is_not_looking_away():
    e = BehaviorEngine()
    t = warmup(e)
    ev, t = run(e, t, 2, yaw=45)            # quay nhanh 2s
    ev2, _ = run(e, t, 3)                   # quay lại nhìn thẳng
    assert not started(ev + ev2, "looking_away")


def test_long_turn_is_looking_away_then_ends():
    e = BehaviorEngine()
    t = warmup(e)
    ev, t = run(e, t, 6, yaw=45)
    assert len(started(ev, "looking_away")) == 1
    ev2, _ = run(e, t, 3)
    ends = [x for x in ev2 if x["type"] == "end" and x["behavior"] == "looking_away"]
    assert len(ends) == 1 and ends[0]["duration"] >= 4


def test_short_noise_gap_does_not_reset_timer():
    """Nhắm mắt 6s nhưng có 1 frame nhiễu mở mắt ở giữa -> vẫn là ngủ."""
    e = BehaviorEngine()
    t = warmup(e)
    ev, t = run(e, t, 3, ear=0.07)
    ev2, t = run(e, t, 0.2, ear=0.30)       # nhiễu 0.2s
    ev3, _ = run(e, t, 3, ear=0.07)
    assert len(started(ev + ev2 + ev3, "sleeping")) == 1


def test_two_neighbors_facing_each_other_is_talking():
    e = BehaviorEngine()
    left = dict(hc=(200.0, 150.0), box=(100.0, 100.0, 300.0, 500.0))
    right = dict(hc=(400.0, 150.0), box=(300.0, 100.0, 500.0, 500.0))
    events = []
    for i in range(4 * FPS):                # mức chuẩn
        t = i / FPS
        events += e.update(t, {1: obs(t, **left), 2: obs(t, **right)})
    for i in range(8 * FPS):                # quay vào nhau 8s
        t = 4 + i / FPS
        events += e.update(t, {1: obs(t, yaw=40, **left), 2: obs(t, yaw=-40, **right)})
    talk = started(events, "talking")
    assert {x["track_id"] for x in talk} == {1, 2}
    assert not started(events, "looking_away")   # nói chuyện được ưu tiên, không báo trùng


def test_attention_score():
    e = BehaviorEngine()
    t = warmup(e)
    run(e, t, 6, ear=0.07)
    assert e.attention_score([1]) == 0.0
