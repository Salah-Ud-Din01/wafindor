import math

import pytest

from app.pdr import HeadingFusion, PdrEngine, StepDetector, WeinbergStepLength, wrap_angle
from tests.synthetic import G, mag_for_heading, walk_path, walk_readings


def _run(readings):
    engine = PdrEngine()
    steps = engine.run((r["sensor"], r["ts"], r["x"], r["y"], r["z"]) for r in readings)
    return engine, steps


def test_wrap_angle():
    assert wrap_angle(0) == 0
    assert wrap_angle(3 * math.pi) == pytest.approx(math.pi)
    assert wrap_angle(-3 * math.pi / 2) == pytest.approx(math.pi / 2)
    assert wrap_angle(2 * math.pi + 0.1) == pytest.approx(0.1)


@pytest.mark.parametrize("n", [5, 20, 50])
def test_step_detector_counts_steps(n):
    det = StepDetector()
    count = 0
    for r in walk_readings(n, 0):
        if r["sensor"] == "acc" and det.update(r["ts"], r["x"], r["y"], r["z"]):
            count += 1
    assert count == n


def test_step_detector_ignores_standing_still():
    det = StepDetector()
    steps = [det.update(1000 + i * 20, 0.05, 0.02, G + 0.1 * math.sin(i)) for i in range(500)]
    assert not any(steps)


def test_step_detector_min_interval():
    """two peaks 100 ms apart (shaking the phone) count as one step at most"""
    det = StepDetector(alpha=1.0)  # no smoothing, to control the signal exactly
    signal = [0, 3, 0, -2, 0, 3, 0, -2, 0]  # peaks at 20 ms and 100 ms
    hits = [det.update(i * 20, 0, 0, G + v) for i, v in enumerate(signal)]
    assert sum(1 for h in hits if h) == 1


def test_weinberg():
    model = WeinbergStepLength(k=0.5)
    # (16)^(1/4) = 2 -> 1.0 m
    assert model.estimate(G + 8, G - 8) == pytest.approx(1.0)
    assert model.estimate(G, G) == model.min_m  # clamped
    assert model.estimate(G + 500, G - 500) == model.max_m


def test_compass_heading_flat():
    hf = HeadingFusion()
    hf.update_acc(0, 0, G)
    for deg in (0, 45, 90, 180, -90):
        h = hf.mag_heading(*mag_for_heading(math.radians(deg)))
        assert wrap_angle(h - math.radians(deg)) == pytest.approx(0, abs=1e-9)


def test_compass_rejects_disturbance():
    hf = HeadingFusion()
    hf.update_acc(0, 0, G)
    assert hf.mag_heading(300, 0, 0) is None  # near a magnet / steel


def test_gyro_integration_turns_right():
    hf = HeadingFusion(mag_gain=0)
    hf.update_acc(0, 0, G)
    hf.heading = 0.0
    # -0.5 rad/s around z (clockwise seen from above) for 2 s -> +1 rad heading
    for i in range(101):
        hf.update_gyro(i * 20, 0, 0, -0.5)
    assert hf.heading == pytest.approx(1.0, abs=1e-6)


def test_fusion_corrects_gyro_drift():
    hf = HeadingFusion(mag_gain=0.02)
    hf.update_acc(0, 0, G)
    mag = mag_for_heading(0.0)
    hf.update_mag(*mag)
    # gyro has a 0.05 rad/s bias, true heading stays 0
    for i in range(1, 50 * 60):
        hf.update_gyro(i * 20, 0, 0, 0.05)
        hf.update_mag(*mag)
    # pure gyro would be off by 3 rad after a minute, fused stays close
    assert abs(hf.heading) < math.radians(5)


def test_pdr_straight_line_north():
    engine, steps = _run(walk_readings(30, 0))
    assert len(steps) == 30
    assert engine.y == pytest.approx(engine.distance_m, rel=0.02)
    assert abs(engine.x) < 0.5
    assert 0.5 < engine.distance_m / 30 < 0.9  # sane step length


def test_pdr_square_returns_home():
    """walk a square, the end point should be close to the start"""
    engine, steps = _run(walk_path([(15, 0), (15, 90), (15, 180), (15, 270)]))
    assert len(steps) == 60
    side = engine.distance_m / 4
    error = math.hypot(engine.x, engine.y)
    assert error < 0.2 * side
