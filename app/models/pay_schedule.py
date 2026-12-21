
import uuid
from datetime import datetime, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Time,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class PaySchedule(Base):
    __tablename__ = "pay_schedules"

    __table_args__ = (
        UniqueConstraint("user_id", name="uq_pay_schedule_user"),

        CheckConstraint(
            "mode IN ('immediate', 'scheduled', 'manual')",
            name="check_pay_schedule_mode",
        ),

        CheckConstraint(
            "frequency IS NULL OR frequency IN "
            "('daily', 'weekly', 'monthly', 'yearly')",
            name="check_pay_schedule_frequency",
        ),

        CheckConstraint(
            "(mode = 'scheduled' AND frequency IS NOT NULL) OR "
            "(mode IN ('immediate', 'manual') AND frequency IS NULL)",
            name="check_pay_schedule_mode_frequency",
        ),

        CheckConstraint(
            "weekday IS NULL OR (weekday >= 0 AND weekday <= 6)",
            name="check_pay_schedule_weekday",
        ),

        CheckConstraint(
            "day_of_month IS NULL OR "
            "(day_of_month >= 1 AND day_of_month <= 31)",
            name="check_pay_schedule_day",
        ),

        CheckConstraint(
            "month_of_year IS NULL OR "
            "(month_of_year >= 1 AND month_of_year <= 12)",
            name="check_pay_schedule_month",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    mode: Mapped[str] = mapped_column(
        String(20),
        default="immediate",
        server_default="immediate",
        nullable=False,
    )

    frequency: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )

    execution_time: Mapped[time] = mapped_column(
        Time(timezone=False),
        default=time(17, 0),
        server_default="17:00:00",
        nullable=False,
    )

    timezone: Mapped[str] = mapped_column(
        String(64),
        default="Africa/Lagos",
        server_default="Africa/Lagos",
        nullable=False,
    )

    weekday: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    day_of_month: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    month_of_year: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default="true",
        nullable=False,
    )

    next_execution_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
    )

    last_execution_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
