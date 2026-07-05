import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.db import get_db
from app.models import Device
from app.schemas import DeviceCreate, DeviceCreated, DeviceOut
from app.security import Principal, generate_api_key, get_principal, hash_key, require_admin

router = APIRouter(prefix="/devices", tags=["devices"])
log = logging.getLogger(__name__)


def _get_device(db: DbSession, device_id: int) -> Device:
    device = db.get(Device, device_id)
    if device is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Device {device_id} not found")
    return device


def _with_key(device: Device, key: str) -> DeviceCreated:
    return DeviceCreated(**DeviceOut.model_validate(device).model_dump(), api_key=key)


@router.post("", response_model=DeviceCreated, status_code=status.HTTP_201_CREATED)
def register_device(
    body: DeviceCreate,
    db: DbSession = Depends(get_db),
    _: Principal = Depends(require_admin),
):
    """Register a phone. The API key is only shown in this response."""
    key = generate_api_key()
    device = Device(
        name=body.name, model=body.model, api_key_hash=hash_key(key), api_key_prefix=key[:12]
    )
    db.add(device)
    db.commit()
    log.info("device registered", extra={"device_id": device.id})
    return _with_key(device, key)


@router.get("", response_model=list[DeviceOut])
def list_devices(db: DbSession = Depends(get_db), _: Principal = Depends(require_admin)):
    return db.scalars(select(Device).order_by(Device.id)).all()


@router.get("/me", response_model=DeviceOut)
def current_device(principal: Principal = Depends(get_principal)):
    """Lets the app check its key works."""
    if principal.device is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Not a device key")
    return principal.device


@router.get("/{device_id}", response_model=DeviceOut)
def get_device(
    device_id: int, db: DbSession = Depends(get_db), _: Principal = Depends(require_admin)
):
    return _get_device(db, device_id)


@router.post("/{device_id}/rotate-key", response_model=DeviceCreated)
def rotate_key(
    device_id: int, db: DbSession = Depends(get_db), _: Principal = Depends(require_admin)
):
    device = _get_device(db, device_id)
    key = generate_api_key()
    device.api_key_hash = hash_key(key)
    device.api_key_prefix = key[:12]
    db.commit()
    log.info("device key rotated", extra={"device_id": device.id})
    return _with_key(device, key)


@router.delete("/{device_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_device(
    device_id: int, db: DbSession = Depends(get_db), _: Principal = Depends(require_admin)
):
    """Deletes the device and all of its sessions and data."""
    device = _get_device(db, device_id)
    db.delete(device)
    db.commit()
    log.info("device deleted", extra={"device_id": device_id})
