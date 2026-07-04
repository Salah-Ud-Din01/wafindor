"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-08-08 14:40:12
"""
import sqlalchemy as sa

from alembic import op

# sqlite only autoincrements INTEGER primary keys (same variant as app/models.py)
BigId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "devices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("model", sa.String(100), nullable=True),
        sa.Column("api_key_hash", sa.String(64), nullable=False),
        sa.Column("api_key_prefix", sa.String(12), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_devices_api_key_hash", "devices", ["api_key_hash"], unique=True)

    op.create_table(
        "sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "device_id",
            sa.Integer(),
            sa.ForeignKey("devices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(100), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("step_count", sa.Integer(), nullable=False),
        sa.Column("distance_m", sa.Float(), nullable=False),
        sa.CheckConstraint("status IN ('active', 'stopped')", name="ck_sessions_status"),
    )
    op.create_index("ix_sessions_device_started", "sessions", ["device_id", "started_at"])

    op.create_table(
        "sensor_readings",
        sa.Column("id", BigId, primary_key=True),
        sa.Column(
            "session_id",
            sa.Integer(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sensor", sa.String(8), nullable=False),
        sa.Column("ts", sa.BigInteger(), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("z", sa.Float(), nullable=False),
        sa.CheckConstraint("sensor IN ('acc', 'gyro', 'mag')", name="ck_readings_sensor"),
        sa.UniqueConstraint("session_id", "sensor", "ts", name="uq_readings_session_sensor_ts"),
    )
    op.create_index("ix_readings_session_ts", "sensor_readings", ["session_id", "ts"])

    op.create_table(
        "steps",
        sa.Column("id", BigId, primary_key=True),
        sa.Column(
            "session_id",
            sa.Integer(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("index", sa.Integer(), nullable=False),
        sa.Column("ts", sa.BigInteger(), nullable=False),
        sa.Column("length_m", sa.Float(), nullable=False),
        sa.Column("heading_rad", sa.Float(), nullable=False),
        sa.UniqueConstraint("session_id", "index", name="uq_steps_session_index"),
    )

    op.create_table(
        "positions",
        sa.Column("id", BigId, primary_key=True),
        sa.Column(
            "session_id",
            sa.Integer(),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ts", sa.BigInteger(), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("z", sa.Float(), nullable=False),
        sa.Column("heading_rad", sa.Float(), nullable=False),
        sa.Column("step_index", sa.Integer(), nullable=True),
        sa.UniqueConstraint("session_id", "ts", name="uq_positions_session_ts"),
    )


def downgrade() -> None:
    op.drop_table("positions")
    op.drop_table("steps")
    op.drop_index("ix_readings_session_ts", table_name="sensor_readings")
    op.drop_table("sensor_readings")
    op.drop_index("ix_sessions_device_started", table_name="sessions")
    op.drop_table("sessions")
    op.drop_index("ix_devices_api_key_hash", table_name="devices")
    op.drop_table("devices")
