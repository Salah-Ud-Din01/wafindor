"""Fake but physically plausible sensor data for tests.

Phone held flat, screen up, top edge pointing where the person walks.
Device frame: x right, y top, z out of the screen (= up when flat).
"""

import math
import random

G = 9.81
EARTH_FIELD = (0.0, 22.0, -40.0)  # east, north, up in uT (roughly central europe)


def mag_for_heading(h: float) -> tuple[float, float, float]:
    e, n, u = EARTH_FIELD
    return (e * math.cos(h) - n * math.sin(h), e * math.sin(h) + n * math.cos(h), u)


def walk_path(
    segments: list[tuple[int, float]],
    rate_hz: int = 50,
    step_hz: float = 1.8,
    bounce: float = 2.5,
    noise: float = 0.15,
    turn_s: float = 1.0,
    t0: int = 1_700_000_000_000,
    seed: int = 1,
) -> list[dict]:
    """segments: [(steps, heading_deg), ...]. Turns between segments take turn_s
    seconds standing still-ish while the gyro reports the rotation."""
    rnd = random.Random(seed)
    dt = 1.0 / rate_hz
    out: list[dict] = []
    t = 0.0
    heading = math.radians(segments[0][1])

    def emit(acc_z_extra: float, gyro_z: float):
        ts = t0 + round(t * 1000)
        out.append(
            {
                "sensor": "acc",
                "ts": ts,
                "x": rnd.gauss(0, noise),
                "y": rnd.gauss(0, noise) + 0.3 * acc_z_extra,
                "z": G + acc_z_extra + rnd.gauss(0, noise),
            }
        )
        out.append(
            {
                "sensor": "gyro",
                "ts": ts,
                "x": rnd.gauss(0, 0.01),
                "y": rnd.gauss(0, 0.01),
                "z": gyro_z + rnd.gauss(0, 0.01),
            }
        )
        mx, my, mz = mag_for_heading(heading)
        out.append(
            {
                "sensor": "mag",
                "ts": ts,
                "x": mx + rnd.gauss(0, 0.8),
                "y": my + rnd.gauss(0, 0.8),
                "z": mz + rnd.gauss(0, 0.8),
            }
        )

    # one second standing still so filters settle
    for _ in range(rate_hz):
        emit(0.0, 0.0)
        t += dt

    for i, (steps, heading_deg) in enumerate(segments):
        target = math.radians(heading_deg)
        if i > 0:
            diff = math.atan2(math.sin(target - heading), math.cos(target - heading))
            n = int(turn_s * rate_hz)
            for _ in range(n):
                rate = diff / turn_s
                heading += rate * dt
                emit(0.0, -rate)  # gyro z is CCW positive, heading is CW
                t += dt
        heading = target
        n = int(steps / step_hz * rate_hz)
        for k in range(n):
            phase = 2 * math.pi * step_hz * k * dt
            # -cos so every step starts and ends at a valley -> exactly `steps` peaks
            emit(-bounce * math.cos(phase), 0.0)
            t += dt

    for _ in range(rate_hz):
        emit(0.0, 0.0)
        t += dt
    return out


def walk_readings(steps: int, heading_deg: float, **kw) -> list[dict]:
    return walk_path([(steps, heading_deg)], **kw)
