"""Bulk inserts that are safe to retry.

The phone retries uploads when the network drops, so the same batch can
arrive twice. Every data table has a unique key (session + ts / index) and we
insert with ON CONFLICT DO NOTHING, so a retry never creates duplicates.
"""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import Session as DbSession

from app.models import Session, Step


def insert_ignore(db: DbSession, model, rows: Sequence[dict[str, Any]]) -> int:
    """Insert rows, skip duplicates, return how many were inserted."""
    if not rows:
        return 0
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        stmt = postgresql.insert(model).on_conflict_do_nothing()
    elif dialect == "sqlite":
        stmt = sqlite.insert(model).on_conflict_do_nothing()
    else:  # pragma: no cover
        raise RuntimeError(f"unsupported dialect {dialect}")
    # rowcount isn't reliable for executemany across drivers, RETURNING is
    result = db.execute(stmt.returning(model.id), list(rows))
    return len(result.all())


def refresh_session_totals(db: DbSession, session_id: int) -> None:
    count, dist = db.execute(
        select(func.count(Step.id), func.coalesce(func.sum(Step.length_m), 0.0)).where(
            Step.session_id == session_id
        )
    ).one()
    db.execute(
        update(Session)
        .where(Session.id == session_id)
        .values(step_count=count, distance_m=float(dist))
    )
