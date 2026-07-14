from fastapi import APIRouter, Depends, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session as DbSession

from app.db import get_db
from app.live import hub
from app.metrics import ACTIVE_SESSIONS
from app.models import Session

router = APIRouter(tags=["system"])


@router.get("/health")
def health(response: Response, db: DbSession = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    if not db_ok:
        response.status_code = 503
    return {
        "status": "ok" if db_ok else "degraded",
        "database": db_ok,
        "ws_clients": hub.client_count,
    }


@router.get("/metrics", include_in_schema=False)
def metrics(db: DbSession = Depends(get_db)):
    # cheap enough to compute on scrape instead of tracking it everywhere
    ACTIVE_SESSIONS.set(
        db.scalar(select(func.count(Session.id)).where(Session.status == "active")) or 0
    )
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
