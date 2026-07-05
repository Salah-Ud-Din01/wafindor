"""API key auth.

Two kinds of callers:
- admin: the dashboard, uses ADMIN_API_KEY
- device: a phone, uses the key it got when it was registered

Device keys are random 32 byte tokens. We only store a sha256 of the key,
so a database leak doesn't leak working keys. sha256 (and not bcrypt) is fine
here because the keys are long random strings, not user passwords, and we need
to look them up on every upload request.
"""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fastapi import Depends, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.config import get_settings
from app.db import get_db
from app.models import Device

KEY_PREFIX = "wfd_"


def generate_api_key() -> str:
    return KEY_PREFIX + secrets.token_urlsafe(32)


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def is_admin_key(key: str) -> bool:
    return hmac.compare_digest(key.encode(), get_settings().admin_api_key.encode())


@dataclass
class Principal:
    kind: str  # "admin" | "device"
    device: Device | None = None

    @property
    def is_admin(self) -> bool:
        return self.kind == "admin"


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing or invalid API key",
        headers={"WWW-Authenticate": "ApiKey"},
    )


def resolve_key(key: str | None, db: DbSession) -> Principal | None:
    if not key:
        return None
    if is_admin_key(key):
        return Principal("admin")
    device = db.scalar(select(Device).where(Device.api_key_hash == hash_key(key)))
    if device is None:
        return None
    # don't write on every request, once a minute is plenty
    now = datetime.now(UTC)
    last = device.last_seen_at
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=UTC)
    if last is None or now - last > timedelta(minutes=1):
        device.last_seen_at = now
        db.commit()
    return Principal("device", device)


def get_principal(
    x_api_key: str | None = Header(default=None),
    db: DbSession = Depends(get_db),
) -> Principal:
    principal = resolve_key(x_api_key, db)
    if principal is None:
        raise _unauthorized()
    return principal


def require_admin(principal: Principal = Depends(get_principal)) -> Principal:
    if not principal.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Admin key required")
    return principal


def require_device(principal: Principal = Depends(get_principal)) -> Principal:
    if principal.kind != "device":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Device key required")
    return principal


def ws_principal(token: str | None = Query(default=None), db: DbSession = Depends(get_db)):
    """Browsers can't set headers on a WebSocket, so the key comes as ?token=."""
    try:
        return resolve_key(token, db)
    finally:
        # don't keep a pooled connection checked out for the whole websocket lifetime
        db.close()
