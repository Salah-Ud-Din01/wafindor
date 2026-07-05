import logging
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from app.db import get_db
from app.live import hub
from app.models import Device, Position, SensorReading, Session
from app.schemas import SessionCreate, SessionDetail, SessionList, SessionOut
from app.security import Principal, get_principal, require_admin, require_device

router = APIRouter(prefix="/sessions", tags=["sessions"])
log = logging.getLogger(__name__)


def get_session_for(db: DbSession, session_id: int, principal: Principal) -> Session:
    """Load a session, devices may only see their own."""
    s = db.get(Session, session_id)
    if s is None or (not principal.is_admin and s.device_id != principal.device.id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Session {session_id} not found")
    return s


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


@router.post("", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def start_session(
    body: SessionCreate,
    background: BackgroundTasks,
    db: DbSession = Depends(get_db),
    principal: Principal = Depends(require_device),
):
    device = principal.device
    # a phone records one session at a time, close anything left open (app crash etc)
    for old in db.scalars(
        select(Session).where(Session.device_id == device.id, Session.status == "active")
    ):
        old.status = "stopped"
        old.stopped_at = datetime.now(UTC)
    s = Session(device_id=device.id, name=body.name)
    db.add(s)
    db.commit()
    log.info("session started", extra={"session_id": s.id, "device_id": device.id})
    out = SessionOut.model_validate(s)
    background.add_task(
        hub.publish,
        {"type": "session_started", "session_id": s.id, "data": out.model_dump(mode="json")},
    )
    return out


@router.get("", response_model=SessionList)
def list_sessions(
    device_id: int | None = None,
    status_: Literal["active", "stopped"] | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: DbSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
):
    q = select(Session)
    if not principal.is_admin:
        q = q.where(Session.device_id == principal.device.id)
    elif device_id is not None:
        q = q.where(Session.device_id == device_id)
    if status_:
        q = q.where(Session.status == status_)
    total = db.scalar(select(func.count()).select_from(q.subquery()))
    items = db.scalars(q.order_by(Session.started_at.desc()).limit(limit).offset(offset)).all()
    return SessionList(items=items, total=total)


@router.get("/{session_id}", response_model=SessionDetail)
def get_session(
    session_id: int,
    db: DbSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
):
    s = get_session_for(db, session_id, principal)
    readings = db.scalar(
        select(func.count(SensorReading.id)).where(SensorReading.session_id == s.id)
    )
    positions = db.scalar(select(func.count(Position.id)).where(Position.session_id == s.id))
    end = _as_utc(s.stopped_at) if s.stopped_at else datetime.now(UTC)
    return SessionDetail(
        **SessionOut.model_validate(s).model_dump(),
        device_name=db.get(Device, s.device_id).name,
        reading_count=readings,
        position_count=positions,
        duration_s=round((end - _as_utc(s.started_at)).total_seconds(), 1),
    )


@router.patch("/{session_id}/stop", response_model=SessionOut)
def stop_session(
    session_id: int,
    background: BackgroundTasks,
    db: DbSession = Depends(get_db),
    principal: Principal = Depends(get_principal),
):
    s = get_session_for(db, session_id, principal)
    if s.status == "stopped":
        return s  # stopping twice is fine (app retries)
    s.status = "stopped"
    s.stopped_at = datetime.now(UTC)
    db.commit()
    log.info("session stopped", extra={"session_id": s.id, "steps": s.step_count})
    out = SessionOut.model_validate(s)
    background.add_task(
        hub.publish,
        {"type": "session_stopped", "session_id": s.id, "data": out.model_dump(mode="json")},
    )
    return out


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: int,
    db: DbSession = Depends(get_db),
    principal: Principal = Depends(require_admin),
):
    s = get_session_for(db, session_id, principal)
    db.delete(s)
    db.commit()
