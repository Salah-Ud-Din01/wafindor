from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator


def _utc(dt: datetime | None) -> datetime | None:
    # always answer in UTC. sqlite (tests) hands back naive datetimes,
    # postgres uses the connection's timezone
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


UtcDatetime = Annotated[datetime, AfterValidator(_utc)]

SensorType = Literal["acc", "gyro", "mag"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- devices ---------------------------------------------------------------


class DeviceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    model: str | None = Field(default=None, max_length=100)


class DeviceOut(ORM):
    id: int
    name: str
    model: str | None
    api_key_prefix: str
    created_at: UtcDatetime
    last_seen_at: UtcDatetime | None


class DeviceCreated(DeviceOut):
    # only returned once, at registration / key rotation
    api_key: str


# --- sessions --------------------------------------------------------------


class SessionCreate(BaseModel):
    name: str | None = Field(default=None, max_length=100)


class SessionOut(ORM):
    id: int
    device_id: int
    name: str | None
    status: str
    started_at: UtcDatetime
    stopped_at: UtcDatetime | None
    step_count: int
    distance_m: float


class SessionDetail(SessionOut):
    device_name: str
    reading_count: int
    position_count: int
    duration_s: float


class SessionList(BaseModel):
    items: list[SessionOut]
    total: int


# --- uploads ---------------------------------------------------------------


class ReadingIn(BaseModel):
    sensor: SensorType
    ts: int = Field(gt=0, description="unix epoch in ms")
    x: float
    y: float
    z: float


class ReadingBatch(BaseModel):
    readings: list[ReadingIn] = Field(min_length=1)


class ReadingOut(ORM):
    sensor: str
    ts: int
    x: float
    y: float
    z: float


class StepIn(BaseModel):
    index: int = Field(ge=0)
    ts: int = Field(gt=0)
    length_m: float = Field(gt=0, lt=3)
    heading_rad: float


class StepBatch(BaseModel):
    steps: list[StepIn] = Field(min_length=1)


class StepOut(ORM):
    index: int
    ts: int
    length_m: float
    heading_rad: float


class PositionIn(BaseModel):
    ts: int = Field(gt=0)
    x: float
    y: float
    z: float = 0.0
    heading_rad: float = 0.0
    step_index: int | None = Field(default=None, ge=0)

    @field_validator("x", "y", "z")
    @classmethod
    def finite(cls, v: float) -> float:
        if v != v or abs(v) > 1e6:  # NaN or absurd
            raise ValueError("coordinate out of range")
        return v


class PositionBatch(BaseModel):
    positions: list[PositionIn] = Field(min_length=1)


class IngestResult(BaseModel):
    received: int
    inserted: int


class TrajectoryPoint(BaseModel):
    ts: int
    t: float  # seconds since first point
    x: float
    y: float
    z: float
    heading_rad: float
    speed: float  # m/s, smoothed


class Trajectory(BaseModel):
    session_id: int
    points: list[TrajectoryPoint]
    distance_m: float
    bounds: dict[str, float]


class ProcessResult(BaseModel):
    steps: int
    positions: int
    distance_m: float


# --- stats -----------------------------------------------------------------


class OverviewStats(BaseModel):
    devices: int
    sessions: int
    active_sessions: int
    readings: int
    steps: int
    distance_m: float
    readings_last_minute: int


class DeviceStats(BaseModel):
    device_id: int
    sessions: int
    readings: int
    steps: int
    distance_m: float
    last_session_at: UtcDatetime | None
