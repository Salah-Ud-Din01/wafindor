"""Sensor data, steps, positions and the trajectory of a session."""

import logging
import math

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession

from app.config import Settings, get_settings
from app.db import get_db
from app.ingest import insert_ignore, refresh_session_totals
from app.live import hub
from app.metrics import POSITIONS_INGESTED, READINGS_INGESTED, STEPS_INGESTED
from app.models import Position, SensorReading, Session, Step
from app.pdr import PdrEngine, WeinbergStepLength
from app.routers.sessions import get_session_for
from app.schemas import (
    IngestResult,
    PositionBatch,
    ProcessResult,
    ReadingBatch,
    ReadingOut,
    SensorType,
    StepBatch,
    StepOut,
    Trajectory,
    TrajectoryPoint,
)
from app.security import Principal, get_principal, require_device

router = APIRouter(prefix="/sessions/{session_id}", tags=["data"])
log = logging.getLogger(__name__)


def _writable_session(db: DbSession, session_id: int, principal: Principal) -> Session:
    s = get_session_for(db, session_id, principal)
    if s.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Session is stopped")
    return s


def _downsample(items: list, n: int) -> list:
    if len(items) <= n:
        return items
    step = len(items) / n
    return [items[int(i * step)] for i in range(n)]


@router.post("/readings", response_model=IngestResult, status_code=status.HTTP_201_CREATED)
def upload_readings(
    session_id: int,
    batch: ReadingBatch,
    background: BackgroundTasks,
    db: DbSession = Depends(get_db),
    principal: Principal = Depends(require_device),
    settings: Settings = Depends(get_settings),
):
    if len(batch.readings) > settings.max_readings_per_batch:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"Max {settings.max_readings_per_batch} readings per batch",
        )
    s = _writable_session(db, session_id, principal)
    rows = [{"session_id": s.id, **r.model_dump()} for r in batch.readings]
    inserted = insert_ignore(db, SensorReading, rows)
    db.commit()

    by_sensor: dict[str, list] = {}
    for r in batch.readings:
        by_sensor.setdefault(r.sensor, []).append(r)
    for sensor, items in by_sensor.items():
        READINGS_INGESTED.labels(sensor).inc(len(items))

    # dashboard only needs enough points for a chart
    n = settings.live_readings_per_batch
    live = {
        sensor: [[r.ts, r.x, r.y, r.z] for r in _downsample(sorted(items, key=lambda r: r.ts), n)]
        for sensor, items in by_sensor.items()
    }
    background.add_task(
        hub.publish,
        {"type": "readings", "session_id": s.id, "device_id": s.device_id, "data": live},
    )
    return IngestResult(received=len(rows), inserted=inserted)


@router.get("/readings", response_model=list[ReadingOut])
def get_readings(
    session_id: int,
    sensor: SensorType | None = None,
    after_ts: int | None = Query(default=None, description="only readings with ts > after_ts"),
    limit: int = Query(default=2000, ge=1, le=10000),
    db: DbSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
):
    s = get_session_for(db, session_id, principal)
    q = select(SensorReading).where(SensorReading.session_id == s.id)
    if sensor:
        q = q.where(SensorReading.sensor == sensor)
    if after_ts is not None:
        q = q.where(SensorReading.ts > after_ts)
    return db.scalars(q.order_by(SensorReading.ts).limit(limit)).all()


@router.post("/steps", response_model=IngestResult, status_code=status.HTTP_201_CREATED)
def upload_steps(
    session_id: int,
    batch: StepBatch,
    background: BackgroundTasks,
    db: DbSession = Depends(get_db),
    principal: Principal = Depends(require_device),
):
    s = _writable_session(db, session_id, principal)
    rows = [{"session_id": s.id, **st.model_dump()} for st in batch.steps]
    inserted = insert_ignore(db, Step, rows)
    refresh_session_totals(db, s.id)
    db.commit()
    db.refresh(s)
    STEPS_INGESTED.inc(inserted)
    background.add_task(
        hub.publish,
        {
            "type": "steps",
            "session_id": s.id,
            "device_id": s.device_id,
            "data": {"step_count": s.step_count, "distance_m": round(s.distance_m, 2)},
        },
    )
    return IngestResult(received=len(rows), inserted=inserted)


@router.get("/steps", response_model=list[StepOut])
def get_steps(
    session_id: int,
    db: DbSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
):
    s = get_session_for(db, session_id, principal)
    return db.scalars(select(Step).where(Step.session_id == s.id).order_by(Step.index)).all()


@router.post("/positions", response_model=IngestResult, status_code=status.HTTP_201_CREATED)
def upload_positions(
    session_id: int,
    batch: PositionBatch,
    background: BackgroundTasks,
    db: DbSession = Depends(get_db),
    principal: Principal = Depends(require_device),
    settings: Settings = Depends(get_settings),
):
    if len(batch.positions) > settings.max_positions_per_batch:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            f"Max {settings.max_positions_per_batch} positions per batch",
        )
    s = _writable_session(db, session_id, principal)
    rows = [{"session_id": s.id, **p.model_dump()} for p in batch.positions]
    inserted = insert_ignore(db, Position, rows)
    db.commit()
    POSITIONS_INGESTED.inc(inserted)
    background.add_task(
        hub.publish,
        {
            "type": "positions",
            "session_id": s.id,
            "device_id": s.device_id,
            "data": [p.model_dump() for p in sorted(batch.positions, key=lambda p: p.ts)],
        },
    )
    return IngestResult(received=len(rows), inserted=inserted)


def build_trajectory(session_id: int, positions: list[Position]) -> Trajectory:
    points: list[TrajectoryPoint] = []
    distance = 0.0
    speed = 0.0
    if positions:
        t0 = positions[0].ts
        prev = None
        for p in positions:
            if prev is not None:
                d = math.dist((p.x, p.y, p.z), (prev.x, prev.y, prev.z))
                distance += d
                dt = (p.ts - prev.ts) / 1000.0
                if dt > 0:
                    raw = min(d / dt, 5.0)  # anything faster is a glitch, not walking
                    # light smoothing, step-by-step speed is very jumpy
                    speed = raw if len(points) == 1 else 0.7 * speed + 0.3 * raw
            points.append(
                TrajectoryPoint(
                    ts=p.ts,
                    t=round((p.ts - t0) / 1000.0, 3),
                    x=p.x,
                    y=p.y,
                    z=p.z,
                    heading_rad=p.heading_rad,
                    speed=round(speed, 3),
                )
            )
            prev = p
    bounds = {
        f"{fn}_{axis}": fn_(getattr(p, axis) for p in positions) if positions else 0.0
        for axis in ("x", "y", "z")
        for fn, fn_ in (("min", min), ("max", max))
    }
    return Trajectory(
        session_id=session_id, points=points, distance_m=round(distance, 2), bounds=bounds
    )


@router.get("/trajectory", response_model=Trajectory)
def get_trajectory(
    session_id: int,
    db: DbSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
):
    """Full path of a session, with time and speed per point, for the 3D view."""
    s = get_session_for(db, session_id, principal)
    positions = db.scalars(
        select(Position).where(Position.session_id == s.id).order_by(Position.ts)
    ).all()
    return build_trajectory(s.id, list(positions))


@router.post("/process", response_model=ProcessResult)
def process_session(
    session_id: int,
    k: float = Query(default=0.48, gt=0.1, lt=1.0, description="Weinberg constant"),
    db: DbSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
):
    """Run PDR on the stored raw readings and replace steps/positions.

    Useful to re-run with a different K, or for sessions where the phone only
    uploaded raw data.
    """
    s = get_session_for(db, session_id, principal)
    readings = db.execute(
        select(
            SensorReading.sensor,
            SensorReading.ts,
            SensorReading.x,
            SensorReading.y,
            SensorReading.z,
        )
        .where(SensorReading.session_id == s.id)
        .order_by(SensorReading.ts, SensorReading.id)
    ).all()
    if not readings:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Session has no readings")

    engine = PdrEngine(step_length=WeinbergStepLength(k=k))
    steps = engine.run(readings)

    db.execute(delete(Step).where(Step.session_id == s.id))
    db.execute(delete(Position).where(Position.session_id == s.id))
    insert_ignore(
        db,
        Step,
        [
            {
                "session_id": s.id,
                "index": st.index,
                "ts": st.ts,
                "length_m": st.length_m,
                "heading_rad": st.heading_rad,
            }
            for st in steps
        ],
    )
    first_ts = readings[0][1]
    insert_ignore(
        db,
        Position,
        [{"session_id": s.id, "ts": first_ts - 1, "x": 0.0, "y": 0.0, "z": 0.0}]
        + [
            {
                "session_id": s.id,
                "ts": st.ts,
                "x": st.x,
                "y": st.y,
                "z": 0.0,
                "heading_rad": st.heading_rad,
                "step_index": st.index,
            }
            for st in steps
        ],
    )
    refresh_session_totals(db, s.id)
    db.commit()
    log.info("session processed", extra={"session_id": s.id, "steps": len(steps)})
    return ProcessResult(
        steps=len(steps), positions=len(steps) + 1, distance_m=round(engine.distance_m, 2)
    )
