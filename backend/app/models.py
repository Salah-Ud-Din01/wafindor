from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

# sqlite only autoincrements INTEGER PRIMARY KEY, so use plain Integer there (tests)
BigId = BigInteger().with_variant(Integer, "sqlite")

SENSOR_TYPES = ("acc", "gyro", "mag")


def utcnow() -> datetime:
    return datetime.now(UTC)


class Device(Base):
    __tablename__ = "devices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    model: Mapped[str | None] = mapped_column(String(100))
    api_key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    api_key_prefix: Mapped[str] = mapped_column(String(12))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    sessions: Mapped[list["Session"]] = relationship(
        back_populates="device", cascade="all, delete-orphan", passive_deletes=True
    )


class Session(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'stopped')", name="ck_sessions_status"),
        Index("ix_sessions_device_started", "device_id", "started_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    name: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(16), default="active")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    stopped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    step_count: Mapped[int] = mapped_column(Integer, default=0)
    distance_m: Mapped[float] = mapped_column(Float, default=0.0)

    device: Mapped[Device] = relationship(back_populates="sessions")


class SensorReading(Base):
    __tablename__ = "sensor_readings"
    __table_args__ = (
        CheckConstraint("sensor IN ('acc', 'gyro', 'mag')", name="ck_readings_sensor"),
        # also makes re-uploads of the same batch idempotent
        UniqueConstraint("session_id", "sensor", "ts", name="uq_readings_session_sensor_ts"),
        Index("ix_readings_session_ts", "session_id", "ts"),
    )

    id: Mapped[int] = mapped_column(BigId, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"))
    sensor: Mapped[str] = mapped_column(String(8))
    ts: Mapped[int] = mapped_column(BigInteger)  # unix epoch, milliseconds
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    z: Mapped[float] = mapped_column(Float)


class Step(Base):
    __tablename__ = "steps"
    __table_args__ = (UniqueConstraint("session_id", "index", name="uq_steps_session_index"),)

    id: Mapped[int] = mapped_column(BigId, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"))
    index: Mapped[int] = mapped_column(Integer)
    ts: Mapped[int] = mapped_column(BigInteger)
    length_m: Mapped[float] = mapped_column(Float)
    heading_rad: Mapped[float] = mapped_column(Float)


class Position(Base):
    __tablename__ = "positions"
    __table_args__ = (UniqueConstraint("session_id", "ts", name="uq_positions_session_ts"),)

    id: Mapped[int] = mapped_column(BigId, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"))
    ts: Mapped[int] = mapped_column(BigInteger)
    x: Mapped[float] = mapped_column(Float)  # metres east of the start point
    y: Mapped[float] = mapped_column(Float)  # metres north of the start point
    z: Mapped[float] = mapped_column(Float, default=0.0)
    heading_rad: Mapped[float] = mapped_column(Float, default=0.0)
    step_index: Mapped[int | None] = mapped_column(Integer)
