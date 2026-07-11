"""Pedestrian dead reckoning.

Same algorithm as the Android app (android/.../pdr). The server uses it to
reprocess raw readings of a session (POST /sessions/{id}/process), e.g. after
tuning parameters, or for uploads that only contain raw sensor data.

Conventions
- x = metres east, y = metres north of the start point
- heading in radians, 0 = north, clockwise positive (like a compass)
- acc in m/s^2, gyro in rad/s, mag in uT, timestamps in ms
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass, field

GRAVITY = 9.81


def wrap_angle(a: float) -> float:
    """Wrap to (-pi, pi]."""
    return math.atan2(math.sin(a), math.cos(a))


def _norm(v: tuple[float, float, float]) -> float:
    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def _cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


@dataclass
class DetectedStep:
    ts: int
    a_max: float
    a_min: float


class StepDetector:
    """Peak detection on the low-pass filtered acceleration magnitude.

    1. magnitude of the acc vector (orientation independent)
    2. low-pass (EMA) to remove jitter, slow EMA to track gravity/offset
    3. a step is a local max above `peak_threshold` (after removing the offset),
       at least `min_interval_ms` after the previous step, and the signal must
       have gone below `valley_threshold` in between (one peak per stride half)
    """

    def __init__(
        self,
        alpha: float = 0.25,
        gravity_alpha: float = 0.02,
        peak_threshold: float = 1.0,
        valley_threshold: float = -0.4,
        min_interval_ms: int = 280,
        max_interval_ms: int = 2000,
    ) -> None:
        self.alpha = alpha
        self.gravity_alpha = gravity_alpha
        self.peak_threshold = peak_threshold
        self.valley_threshold = valley_threshold
        self.min_interval_ms = min_interval_ms
        self.max_interval_ms = max_interval_ms
        self.reset()

    def reset(self) -> None:
        self._filtered: float | None = None
        self._offset = GRAVITY
        self._prev = 0.0
        self._prev2 = 0.0
        self._prev_ts = 0
        self._last_step_ts: int | None = None
        self._armed = True  # saw a valley since the last step
        self._win_max = -math.inf
        self._win_min = math.inf

    def update(self, ts: int, ax: float, ay: float, az: float) -> DetectedStep | None:
        mag = math.sqrt(ax * ax + ay * ay + az * az)
        if self._filtered is None:
            self._filtered = mag
            self._offset = mag
        self._filtered += self.alpha * (mag - self._filtered)
        self._offset += self.gravity_alpha * (self._filtered - self._offset)
        value = self._filtered - self._offset

        self._win_max = max(self._win_max, self._filtered)
        self._win_min = min(self._win_min, self._filtered)

        if value < self.valley_threshold:
            self._armed = True

        step = None
        # prev is a local max?
        is_peak = self._prev > self._prev2 and self._prev >= value
        if is_peak and self._armed and self._prev > self.peak_threshold:
            since = None if self._last_step_ts is None else self._prev_ts - self._last_step_ts
            if since is None or since >= self.min_interval_ms:
                step = DetectedStep(self._prev_ts, self._win_max, self._win_min)
                self._last_step_ts = self._prev_ts
                self._armed = False
                self._win_max = -math.inf
                self._win_min = math.inf

        self._prev2, self._prev, self._prev_ts = self._prev, value, ts
        return step


@dataclass
class WeinbergStepLength:
    """L = K * (a_max - a_min)^(1/4)

    Weinberg (2002). K depends on the person (leg length), ~0.4-0.55 for
    acc in m/s^2. Clamped to a sane walking range.
    """

    k: float = 0.48
    min_m: float = 0.3
    max_m: float = 1.2

    def estimate(self, a_max: float, a_min: float) -> float:
        diff = max(a_max - a_min, 0.0)
        return min(max(self.k * diff**0.25, self.min_m), self.max_m)


class HeadingFusion:
    """Complementary filter for heading.

    gyro: smooth and responsive, but drifts over time
    magnetometer: absolute, but noisy and disturbed near steel / electronics

    heading = heading + gyro_rate * dt                  (every gyro sample)
    heading = heading + gain * (mag_heading - heading)  (every mag sample)

    With gain ~0.02 at 50 Hz the mag pulls the heading back within a few seconds,
    so short turns follow the gyro and long term drift follows the compass.
    Gravity (low-passed acc) is used to get the rotation around the vertical axis
    and to tilt-compensate the compass, so the phone doesn't need to be flat.
    """

    def __init__(
        self,
        mag_gain: float = 0.02,
        gravity_alpha: float = 0.1,
        mag_min_ut: float = 20.0,
        mag_max_ut: float = 70.0,
    ) -> None:
        self.mag_gain = mag_gain
        self.gravity_alpha = gravity_alpha
        self.mag_min_ut = mag_min_ut
        self.mag_max_ut = mag_max_ut
        self.heading: float | None = None
        self._gravity: tuple[float, float, float] | None = None
        self._last_gyro_ts: int | None = None

    def update_acc(self, ax: float, ay: float, az: float) -> None:
        if self._gravity is None:
            self._gravity = (ax, ay, az)
            return
        g, a = self._gravity, self.gravity_alpha
        self._gravity = (g[0] + a * (ax - g[0]), g[1] + a * (ay - g[1]), g[2] + a * (az - g[2]))

    def update_gyro(self, ts: int, gx: float, gy: float, gz: float) -> None:
        last, self._last_gyro_ts = self._last_gyro_ts, ts
        if last is None or self.heading is None or self._gravity is None:
            return
        dt = (ts - last) / 1000.0
        if dt <= 0 or dt > 0.5:  # gap in data, don't integrate garbage
            return
        g = self._gravity
        gn = _norm(g)
        if gn < 1e-3:
            return
        # rotation rate around "up"; CCW positive, compass heading is CW positive
        yaw_rate = (gx * g[0] + gy * g[1] + gz * g[2]) / gn
        self.heading = wrap_angle(self.heading - yaw_rate * dt)

    def mag_heading(self, mx: float, my: float, mz: float) -> float | None:
        """Tilt compensated compass heading of the phone's y axis (top edge)."""
        if self._gravity is None:
            return None
        field_strength = _norm((mx, my, mz))
        if not (self.mag_min_ut <= field_strength <= self.mag_max_ut):
            return None  # probably magnetic disturbance
        east = _cross((mx, my, mz), self._gravity)
        en = _norm(east)
        if en < 1e-6:
            return None
        east = (east[0] / en, east[1] / en, east[2] / en)
        g = self._gravity
        gn = _norm(g)
        up = (g[0] / gn, g[1] / gn, g[2] / gn)
        north = _cross(up, east)
        # same as SensorManager.getOrientation: atan2(E_y, N_y)
        return math.atan2(east[1], north[1])

    def update_mag(self, mx: float, my: float, mz: float) -> None:
        h = self.mag_heading(mx, my, mz)
        if h is None:
            return
        if self.heading is None:
            self.heading = h
            return
        self.heading = wrap_angle(self.heading + self.mag_gain * wrap_angle(h - self.heading))


@dataclass
class PdrStep:
    index: int
    ts: int
    length_m: float
    heading_rad: float
    x: float
    y: float


@dataclass
class PdrEngine:
    """Glues it together: on every detected step, move length_m along heading."""

    step_detector: StepDetector = field(default_factory=StepDetector)
    step_length: WeinbergStepLength = field(default_factory=WeinbergStepLength)
    heading: HeadingFusion = field(default_factory=HeadingFusion)
    x: float = 0.0
    y: float = 0.0
    step_count: int = 0
    distance_m: float = 0.0

    def on_acc(self, ts: int, x: float, y: float, z: float) -> PdrStep | None:
        self.heading.update_acc(x, y, z)
        detected = self.step_detector.update(ts, x, y, z)
        if detected is None:
            return None
        length = self.step_length.estimate(detected.a_max, detected.a_min)
        h = self.heading.heading or 0.0
        self.x += length * math.sin(h)
        self.y += length * math.cos(h)
        step = PdrStep(self.step_count, detected.ts, length, h, self.x, self.y)
        self.step_count += 1
        self.distance_m += length
        return step

    def on_gyro(self, ts: int, x: float, y: float, z: float) -> None:
        self.heading.update_gyro(ts, x, y, z)

    def on_mag(self, ts: int, x: float, y: float, z: float) -> None:
        self.heading.update_mag(x, y, z)

    def run(self, readings: Iterable[tuple[str, int, float, float, float]]) -> list[PdrStep]:
        """readings: (sensor, ts, x, y, z), sorted by ts."""
        steps = []
        for sensor, ts, x, y, z in readings:
            if sensor == "acc":
                s = self.on_acc(ts, x, y, z)
                if s:
                    steps.append(s)
            elif sensor == "gyro":
                self.on_gyro(ts, x, y, z)
            elif sensor == "mag":
                self.on_mag(ts, x, y, z)
        return steps
