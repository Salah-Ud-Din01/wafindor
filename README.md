<div align="center">

# 🧭 Wafindor

**Indoor walking paths from nothing but the sensors in your phone.**

Start a recording in the Android app, walk around, and watch your path draw itself
live in a web dashboard and in 3D. No GPS, no Wi-Fi beacons, no extra hardware.

[![CI](https://github.com/Salah-Ud-Din01/wafindor/actions/workflows/ci.yml/badge.svg)](https://github.com/Salah-Ud-Din01/wafindor/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?logo=typescript&logoColor=white)
![Kotlin](https://img.shields.io/badge/Kotlin-Android-7F52FF?logo=kotlin&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)

<img src="docs/live.gif" alt="Live dashboard while someone is walking" width="900">

<sub>The overview while a walk is being recorded: raw sensor data, and the path growing step by step.</sub>

</div>

## Why

GPS doesn't work well inside buildings. Wafindor uses **pedestrian dead
reckoning (PDR)** instead: it counts steps from the accelerometer, estimates how
long each step was, and works out the walking direction from the gyroscope and
the magnetometer.

It's a learning project I built in my free time to cover the whole chain, from
sensor maths on the phone to a deployed, monitored server.

## ✨ Features

- 📱 **Android app** that records accelerometer, gyroscope and magnetometer at 50 Hz and runs PDR live on the phone, even offline
- 👣 **Step detection, step length and heading** with a gyro + compass complementary filter, implemented in Kotlin *and* Python with matching results
- ⚡ **Live dashboard** (React + TypeScript): sensor charts, live path and activity feed over WebSocket
- 🧊 **3D viewer** (three.js): replay a walk colored by speed, with time as height
- 🔁 **Reliable uploads**: batching, retries and idempotent inserts, so nothing is counted twice
- 🐳 **One command to run it all** with Docker Compose, nginx and TLS
- 📊 **Monitoring**: Prometheus metrics and a ready-made Grafana dashboard
- ✅ **CI/CD**: 50 backend tests, lint, Android build and auto-deploy with GitHub Actions
- 🤖 **Simulator** that walks for you, so you can try everything without a phone

## 📸 Screenshots

| Session details | 3D viewer |
|---|---|
| ![Session details with path and step lengths](docs/session.png) | ![3D view of a walk colored by speed](docs/viewer3d.png) |

<details>
<summary><b>Overview after a walk</b></summary>

![Dashboard overview](docs/overview.png)

</details>

## 🚀 Quick start

You need [Docker Desktop](https://www.docker.com/products/docker-desktop/)
(on Windows with WSL 2) and Git. On Windows run the commands in Git Bash.

```bash
git clone https://github.com/Salah-Ud-Din01/wafindor.git
cd wafindor
cp .env.example .env          # then change the passwords / keys in .env
./scripts/dev-cert.sh         # self-signed certificate for https://localhost
docker compose up -d --build
```

| What | Where |
|---|---|
| Dashboard | https://localhost (accept the certificate warning once) |
| API docs (Swagger) | https://localhost/api/docs |
| Grafana | https://localhost/grafana/ (user/password from `.env`) |

Log in to the dashboard with `ADMIN_API_KEY` from your `.env`.

### 🚶 Try it without a phone

The simulator pretends to be a phone: it generates realistic walking sensor data
at 50 Hz, runs the same PDR code and uploads it live.

```bash
python scripts/simulate_walk.py --admin-key <ADMIN_API_KEY> --insecure --minutes 3
```

Open the dashboard while it runs and the charts and path update live. Then open
the session in the 3D view and switch on "Time as height". Needs Python 3.12+, no
extra packages.

<details>
<summary><b>Run the backend and dashboard without Docker</b></summary>

```bash
# backend (needs a postgres, or DATABASE_URL=sqlite:///wafindor.db for a quick try)
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: source .venv/Scripts/activate
pip install -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload

# dashboard, in another terminal: http://localhost:5173 (proxies /api to :8000)
cd dashboard
npm install
npm run dev
```

</details>

## 🏗️ Architecture

```mermaid
flowchart LR
    subgraph Phone["Android phone"]
        S[SensorService<br/>acc / gyro / mag 50 Hz] --> P[PDR engine<br/>steps + heading]
        P --> U[Uploader<br/>batches + retry]
        S --> U
    end

    subgraph Server["Docker on Ubuntu"]
        N[nginx<br/>TLS, routing]
        B[FastAPI backend]
        DB[(PostgreSQL)]
        D[Dashboard<br/>React + three.js]
        PR[Prometheus]
        G[Grafana]
    end

    U -- "HTTPS /api" --> N
    N -- "/api" --> B
    N -- "/" --> D
    N -- "/grafana" --> G
    B --> DB
    B -- "WebSocket /ws/live" --> N
    PR -- "scrape /metrics" --> B
    G --> PR
    Browser((Browser)) --> N
```

- The **phone** runs PDR itself, so the path is available instantly and offline.
  It uploads raw readings, steps and positions in batches about once a second.
- The **backend** stores everything in PostgreSQL and pushes new data to every
  open dashboard over a WebSocket.
- **nginx** terminates TLS and routes `/` (dashboard), `/api/` (backend),
  `/ws/` (WebSocket) and `/grafana/`.
- **Prometheus** scrapes the backend's `/metrics` inside the Docker network,
  **Grafana** shows it.

## 🧮 How the PDR algorithm works

Implemented twice with identical results: `android/.../pdr/` (Kotlin, runs live
on the phone) and `backend/app/pdr.py` (Python, for reprocessing). A Kotlin unit
test checks that the same synthetic walk gives exactly the distance the Python
version computes, so the two can't silently drift apart.

Coordinates: `x` = metres east, `y` = metres north of the start. Heading is in
radians, 0 = north, clockwise positive, like a compass.

### 1. Step detection

Walking makes the body bounce once per step, which shows up as a wave in the
acceleration.

1. Take the **magnitude** `|a| = sqrt(ax² + ay² + az²)`. It doesn't depend on
   how the phone is held.
2. Smooth it with a low-pass filter (exponential moving average, α = 0.25) and
   subtract a much slower average (α = 0.02) that tracks gravity.
3. A step is a **local peak** above 1.0 m/s², at least 280 ms after the previous
   step, and only if the signal dipped below −0.4 m/s² since then. The last two
   rules stop one bounce from counting as two steps, and shaking the phone from
   counting as walking.

### 2. Step length (Weinberg model)

```
L = K · (a_max − a_min)^(1/4)
```

Longer steps make a bigger vertical bounce. `a_max` / `a_min` are the extremes of
the filtered acceleration during the step. K ≈ 0.48 by default, clamped to
0.3–1.2 m.

### 3. Heading: complementary filter

| | Good | Bad |
|---|---|---|
| Gyroscope | smooth, reacts instantly to turns | integrating it drifts over time |
| Magnetometer | absolute direction | noisy, disturbed by steel and electronics |

The filter combines them:

```
every gyro sample:  heading += yaw_rate · dt
every mag sample:   heading += 0.02 · (compass_heading − heading)
```

Short-term the gyro wins (turns are smooth), long-term the compass wins (no
drift). Gravity from the accelerometer gives the rotation around the *vertical*
axis and tilt-compensates the compass, so the phone doesn't have to be flat.
Compass readings outside 20–70 µT (Earth's field is ~25–65 µT) are ignored as
magnetic disturbances.

### 4. Position

On every step: `x += L · sin(heading)`, `y += L · cos(heading)`.

## 📱 Android app

Open the `android/` folder in Android Studio and run it on a phone (sensors in
the emulator are too limited for walking). Or download the APK that CI builds:
**Actions → latest CI run → `wafindor-debug-apk`**.

1. Dashboard → **Devices** → register a device, copy the API key (shown once).
2. In the app enter the server URL and the key, then **Test connection**.
   - Server: `https://<your-domain>/api`
   - Laptop, Android emulator: `http://10.0.2.2:8000`
   - Laptop, phone on the same Wi-Fi: set `BACKEND_BIND=0.0.0.0:8000` in `.env`,
     restart, and use `http://<laptop-ip>:8000` (debug builds allow plain http)
3. **Start recording**, walk, **Stop**.

The step length constant **K** depends on the person. To calibrate, walk a
known distance (say 20 m), and scale K by `real distance / measured distance`.

## ☁️ Deploy to a server

Target: a fresh Ubuntu 24.04 server with a domain pointing at it.

```bash
ssh you@server
git clone https://github.com/Salah-Ud-Din01/wafindor.git && cd wafindor
sudo ./scripts/setup-server.sh wafindor.example.com you@example.com
```

`setup-server.sh` installs Docker, enables the firewall (SSH, 80, 443),
turns on automatic security updates, writes a `.env` with random secrets, gets a
Let's Encrypt certificate and starts everything. Renewal runs automatically
(certbot container every 12 h, nginx reloads every 6 h).

<details>
<summary><b>Automatic deploys with GitHub Actions</b></summary>

`.github/workflows/deploy.yml` deploys every commit on `main` **after CI passed**.
Add these repository secrets (Settings → Secrets and variables → Actions):

| Secret | Value |
|---|---|
| `SSH_HOST` | server IP or host name |
| `SSH_USER` | user that owns the checkout on the server |
| `SSH_PRIVATE_KEY` | private key of a key pair, public part in the server's `~/.ssh/authorized_keys` |
| `SSH_KNOWN_HOSTS` | output of `ssh-keyscan <host>` |
| `DEPLOY_PATH` | e.g. `/home/deploy/wafindor` |
| `DOMAIN` | e.g. `wafindor.example.com` |

The workflow checks out the exact commit that passed CI, rebuilds with
`docker compose`, and fails if `https://<domain>/api/health` doesn't answer.

</details>

## 🔌 API

All endpoints take an `X-API-Key` header. **Admin** = `ADMIN_API_KEY`
(dashboard), **device** = the key a phone got at registration. Full interactive
docs at `/api/docs`.

Uploads are **idempotent**: every table has a unique key (session + timestamp or
step index) and inserts use `ON CONFLICT DO NOTHING`. The app can safely retry a
batch, the response says how many rows were new. Errors always look like
`{"error": {"code": "...", "message": "...", "details": ...}}`.

<details>
<summary><b>All endpoints</b></summary>

| Method | Path | Who | What |
|---|---|---|---|
| `POST` | `/devices` | admin | register a phone, returns its API key once |
| `GET` | `/devices` | admin | list devices |
| `GET` | `/devices/me` | device | check a device key |
| `GET` | `/devices/{id}` | admin | one device |
| `POST` | `/devices/{id}/rotate-key` | admin | new key, old one stops working |
| `DELETE` | `/devices/{id}` | admin | delete device and all its data |
| `POST` | `/sessions` | device | start a recording |
| `GET` | `/sessions` | both | list, filter `?status=&device_id=&limit=&offset=` |
| `GET` | `/sessions/{id}` | both | details with counts and duration |
| `PATCH` | `/sessions/{id}/stop` | both | stop (idempotent) |
| `DELETE` | `/sessions/{id}` | admin | delete a session |
| `POST` | `/sessions/{id}/readings` | device | batch of raw sensor readings (max 5000) |
| `GET` | `/sessions/{id}/readings` | both | `?sensor=&after_ts=&limit=` |
| `POST` | `/sessions/{id}/steps` | device | detected steps |
| `GET` | `/sessions/{id}/steps` | both | steps of a session |
| `POST` | `/sessions/{id}/positions` | device | PDR positions |
| `GET` | `/sessions/{id}/trajectory` | both | full path with time and speed per point |
| `POST` | `/sessions/{id}/process` | both | re-run PDR on the stored raw readings (`?k=`) |
| `GET` | `/stats/overview` | admin | totals for the dashboard |
| `GET` | `/stats/devices/{id}` | admin | totals for one device |
| `GET` | `/health` | public | health check incl. database |
| `GET` | `/metrics` | internal | Prometheus metrics (blocked by nginx from outside) |
| `WS` | `/ws/live?token=&session_id=` | admin | live events: `readings`, `steps`, `positions`, `session_started`, `session_stopped` |

</details>

## 📊 Monitoring

Grafana (`/grafana/`) comes with a provisioned **Wafindor** dashboard:

- requests per second, by endpoint
- latency p50 / p95 / p99
- error rate (5xx) and errors by status code
- sensor readings per minute, by sensor
- steps and positions per minute
- recording sessions and connected dashboards

The backend's Prometheus metrics use route templates (`/sessions/{session_id}`),
not real paths, so the number of time series stays small. Logs are JSON on
stdout with a request ID on every line (`docker compose logs -f backend`).

## ✅ Tests and CI

```bash
cd backend && python -m pytest       # 50 tests: endpoints, auth, websocket, PDR
cd dashboard && npm run lint && npm run build
gradle -p android :app:testDebugUnitTest   # PDR unit tests
```

The backend tests use a synthetic walker (`backend/tests/synthetic.py`) that
produces realistic accelerometer bounce, gyro turns and a magnetic field, and
check e.g. that 20 steps give exactly 20 detected steps and that walking a square
ends close to the start.

`.github/workflows/ci.yml` runs on every push and pull request:

- **backend:** ruff lint + format, Alembic migrations up / `alembic check` / down,
  all tests against a real PostgreSQL service
- **dashboard:** ESLint, TypeScript, production build
- **android:** PDR unit tests and a debug APK (downloadable from the run)
- **docker:** both images build

## ⚠️ Known limitations

- **PDR drifts.** Every step has a small length and direction error, and they add
  up. Expect a few percent of the walked distance. Real systems correct this with
  map matching, Wi-Fi/BLE fingerprints or known landmarks.
- **Step length needs calibration per person** (constant K).
- **The magnetometer is unreliable indoors** near steel, elevators and
  electronics. The filter rejects obvious outliers, but heading can still be off
  for a while.
- **Phone in a pocket or swinging in the hand:** the heading is where the *phone*
  points, not where the person walks. Detecting the carrying mode is not done.
- **No floors / height.** `z` is always 0. A barometer could add floor changes.
- **The live WebSocket hub is in-process**, so the backend runs as one process.
  Scaling to several instances needs Redis pub/sub or Postgres `LISTEN/NOTIFY`.
- **Upload buffer is in memory.** If the app is killed while offline, unsent data
  is lost. A local database (Room) would fix that.
- **Auth is API keys only.** Fine for a single owner, a real multi-user setup
  would need user accounts (OAuth / sessions).
- **Device timestamps are trusted.** The phone's clock decides `ts`.

## 📁 Project structure

```
backend/        FastAPI app, SQLAlchemy models, Alembic migrations, tests
  app/
    routers/    devices, sessions, data (uploads, trajectory), stats, system, live
    pdr.py      PDR algorithm (python)
    live.py     websocket hub
dashboard/      React + Vite + TypeScript, recharts, react-three-fiber
android/        Kotlin app: SensorService, pdr/, net/ (Retrofit + Uploader), ui/
nginx/          reverse proxy template (TLS, websocket, routing)
monitoring/     prometheus config, grafana datasource + dashboard
scripts/        setup-server.sh, dev-cert.sh, simulate_walk.py
.github/        ci.yml, deploy.yml
```

---

<div align="center">
<sub>Built by <a href="https://github.com/Salah-Ud-Din01">Salah Ud Din</a> as a free-time project.</sub>
</div>
