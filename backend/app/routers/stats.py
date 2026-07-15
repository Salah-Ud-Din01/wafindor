import time

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.db import get_db
from app.models import Device, SensorReading, Session, Step
from app.schemas import DeviceStats, OverviewStats
from app.security import Principal, require_admin

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/overview", response_model=OverviewStats)
def overview(db: DbSession = Depends(get_db), _: Principal = Depends(require_admin)):
    one_minute_ago = int(time.time() * 1000) - 60_000
    return OverviewStats(
        devices=db.scalar(select(func.count(Device.id))),
        sessions=db.scalar(select(func.count(Session.id))),
        active_sessions=db.scalar(select(func.count(Session.id)).where(Session.status == "active")),
        readings=db.scalar(select(func.count(SensorReading.id))),
        steps=db.scalar(select(func.count(Step.id))),
        distance_m=round(db.scalar(select(func.coalesce(func.sum(Session.distance_m), 0.0))), 2),
        readings_last_minute=db.scalar(
            select(func.count(SensorReading.id)).where(SensorReading.ts > one_minute_ago)
        ),
    )


@router.get("/devices/{device_id}", response_model=DeviceStats)
def device_stats(
    device_id: int, db: DbSession = Depends(get_db), _: Principal = Depends(require_admin)
):
    if db.get(Device, device_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Device {device_id} not found")
    sessions, distance, steps, last = db.execute(
        select(
            func.count(Session.id),
            func.coalesce(func.sum(Session.distance_m), 0.0),
            func.coalesce(func.sum(Session.step_count), 0),
            func.max(Session.started_at),
        ).where(Session.device_id == device_id)
    ).one()
    readings = db.scalar(
        select(func.count(SensorReading.id))
        .join(Session, Session.id == SensorReading.session_id)
        .where(Session.device_id == device_id)
    )
    return DeviceStats(
        device_id=device_id,
        sessions=sessions,
        readings=readings,
        steps=steps,
        distance_m=round(distance, 2),
        last_session_at=last,
    )
