#!/usr/bin/env python3
"""Pretend to be a phone: generate walking sensor data and upload it live.

Useful without an Android phone, and for demos. It generates raw
accelerometer / gyroscope / magnetometer data at 50 Hz, runs the same PDR
code as the backend on it, and uploads readings, steps and positions every
second, exactly like the app does.

    python scripts/simulate_walk.py --admin-key <key> --insecure

Only needs the standard library (plus backend/app/pdr.py from this repo).
"""

from __future__ import annotations

import argparse
import json
import math
import random
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.pdr import PdrEngine  # noqa: E402

G = 9.81
RATE_HZ = 50
EARTH_FIELD = (0.0, 22.0, -40.0)  # east, north, up (uT)


class Api:
    def __init__(self, base: str, key: str, insecure: bool = False):
        self.base = base.rstrip("/")
        self.key = key
        # --insecure: accept the self-signed dev certificate from scripts/dev-cert.sh
        self.ctx = ssl._create_unverified_context() if insecure else None

    def call(self, method: str, path: str, body=None, retries: int = 3):
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(retries + 1):
            req = urllib.request.Request(
                self.base + path,
                data=data,
                method=method,
                headers={"X-API-Key": self.key, "Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(req, timeout=10, context=self.ctx) as res:
                    raw = res.read()
                    return json.loads(raw) if raw else None
            except urllib.error.HTTPError as e:
                if e.code < 500 or attempt == retries:
                    raise SystemExit(f"{method} {path} -> {e.code}: {e.read().decode()}") from e
            except urllib.error.URLError as e:
                if attempt == retries:
                    raise SystemExit(f"can't reach {self.base}: {e.reason}") from e
            time.sleep(0.5 * 2**attempt)


class Walker:
    """A person walking around: straight bits, turns, small pauses."""

    def __init__(self, seed: int | None = None):
        self.rnd = random.Random(seed)
        self.heading = self.rnd.uniform(-math.pi, math.pi)
        self.t = 0.0
        self.phase = 0.0
        self.step_hz = 1.8
        self.bounce = 2.5
        self._plan_segment()

    def _plan_segment(self):
        r = self.rnd.random()
        if r < 0.08:
            self.mode, self.left = "pause", self.rnd.uniform(1, 3)
        elif r < 0.5:
            turn = self.rnd.choice([90, -90, 45, -45, 180, 30, -30])
            self.mode, self.left = "turn", 1.0
            self.turn_rate = math.radians(turn) / self.left
        else:
            self.mode, self.left = "walk", self.rnd.uniform(3, 9)
            self.step_hz = self.rnd.uniform(1.6, 2.0)
            self.bounce = self.rnd.uniform(2.0, 3.0)

    def sample(self):
        """Next 20 ms of sensor data: (acc, gyro, mag) in the phone frame."""
        dt = 1.0 / RATE_HZ
        rnd = self.rnd
        bounce = 0.0
        gyro_z = 0.0
        if self.mode == "walk":
            self.phase += 2 * math.pi * self.step_hz * dt
            bounce = -self.bounce * math.cos(self.phase)
            # real walking wobbles a little
            gyro_z = 0.15 * math.sin(self.phase / 2)
            self.heading -= gyro_z * dt
        elif self.mode == "turn":
            self.heading += self.turn_rate * dt
            gyro_z = -self.turn_rate
        self.left -= dt
        if self.left <= 0 and (self.mode != "walk" or math.cos(self.phase) > 0.99):
            self.phase = 0.0
            self._plan_segment()

        h = self.heading
        e, n, u = EARTH_FIELD
        acc = (rnd.gauss(0, 0.15), 0.3 * bounce + rnd.gauss(0, 0.15), G + bounce + rnd.gauss(0, 0.15))
        gyro = (rnd.gauss(0, 0.01), rnd.gauss(0, 0.01), gyro_z + rnd.gauss(0, 0.01))
        mag = (
            e * math.cos(h) - n * math.sin(h) + rnd.gauss(0, 0.8),
            e * math.sin(h) + n * math.cos(h) + rnd.gauss(0, 0.8),
            u + rnd.gauss(0, 0.8),
        )
        self.t += dt
        return acc, gyro, mag


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--api", default="https://localhost/api", help="API base url")
    p.add_argument("--admin-key", help="registers a new 'simulator' device with this key")
    p.add_argument("--device-key", help="use an existing device key instead")
    p.add_argument("--minutes", type=float, default=3, help="how long to walk")
    p.add_argument("--speed", type=float, default=1.0, help="2 = twice as fast as real time")
    p.add_argument("--name", default="simulated walk")
    p.add_argument("--seed", type=int)
    p.add_argument("--insecure", action="store_true", help="skip tls verification (local self-signed cert)")
    args = p.parse_args()

    if args.device_key:
        key = args.device_key
    elif args.admin_key:
        dev = Api(args.api, args.admin_key, args.insecure).call("POST", "/devices", {"name": "simulator", "model": "python"})
        key = dev["api_key"]
        print(f"registered device #{dev['id']}")
    else:
        p.error("pass --admin-key or --device-key")

    api = Api(args.api, key, args.insecure)
    session = api.call("POST", "/sessions", {"name": args.name})
    sid = session["id"]
    print(f"session #{sid} started, walking for {args.minutes} min (ctrl+c to stop)")

    walker = Walker(args.seed)
    engine = PdrEngine()
    t0 = int(time.time() * 1000)
    api.call("POST", f"/sessions/{sid}/positions", {"positions": [{"ts": t0, "x": 0, "y": 0}]})
    total = int(args.minutes * 60 * RATE_HZ)
    i = 0
    try:
        while i < total:
            tick = time.monotonic()
            readings, steps, positions = [], [], []
            for _ in range(RATE_HZ):  # one second of data per upload
                ts = t0 + round((i + 1) * 1000 / RATE_HZ)
                acc, gyro, mag = walker.sample()
                for sensor, v in (("acc", acc), ("gyro", gyro), ("mag", mag)):
                    readings.append({"sensor": sensor, "ts": ts, "x": v[0], "y": v[1], "z": v[2]})
                engine.on_gyro(ts, *gyro)
                engine.on_mag(ts, *mag)
                st = engine.on_acc(ts, *acc)
                if st:
                    steps.append(
                        {"index": st.index, "ts": st.ts, "length_m": st.length_m, "heading_rad": st.heading_rad}
                    )
                    positions.append(
                        {"ts": st.ts, "x": st.x, "y": st.y, "heading_rad": st.heading_rad, "step_index": st.index}
                    )
                i += 1
            api.call("POST", f"/sessions/{sid}/readings", {"readings": readings})
            if steps:
                api.call("POST", f"/sessions/{sid}/steps", {"steps": steps})
                api.call("POST", f"/sessions/{sid}/positions", {"positions": positions})
            print(f"\r{engine.step_count} steps, {engine.distance_m:.1f} m   ", end="", flush=True)
            time.sleep(max(0.0, 1.0 / args.speed - (time.monotonic() - tick)))
    except KeyboardInterrupt:
        pass
    api.call("PATCH", f"/sessions/{sid}/stop")
    print(f"\nsession #{sid} stopped")


if __name__ == "__main__":
    main()
