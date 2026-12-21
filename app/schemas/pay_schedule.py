
from datetime import datetime, time
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PayScheduleUpdate(BaseModel):
    mode: Literal["immediate", "scheduled", "manual"]

    frequency: Literal[
        "daily",
        "weekly",
        "monthly",
        "yearly",
    ] | None = None

    execution_time: time = time(17, 0)

    timezone: str = "Africa/Lagos"

    # Monday=0, Sunday=6
    weekday: int | None = Field(default=None, ge=0, le=6)

    day_of_month: int | None = Field(default=None, ge=1, le=31)

    month_of_year: int | None = Field(default=None, ge=1, le=12)

    @model_validator(mode="after")
    def validate_schedule(self):

        try:
            ZoneInfo(self.timezone)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("A valid IANA timezone is required.")

        if self.mode in ("immediate", "manual"):

            if any([
                self.frequency is not None,
                self.weekday is not None,
                self.day_of_month is not None,
                self.month_of_year is not None,
            ]):
                raise ValueError(
                    "Immediate and manual modes cannot have scheduled frequency or calendar settings."
                )

        elif self.mode == "scheduled":

            if self.frequency is None:
                raise ValueError(
                    "Scheduled mode requires a frequency."
                )

            if self.frequency == "daily":

                if any([
                    self.weekday is not None,
                    self.day_of_month is not None,
                    self.month_of_year is not None,
                ]):
                    raise ValueError(
                        "Daily schedules only require an execution time."
                    )

            elif self.frequency == "weekly":

                if self.weekday is None:
                    raise ValueError(
                        "Weekly schedules require a weekday."
                    )

                if any([
                    self.day_of_month is not None,
                    self.month_of_year is not None,
                ]):
                    raise ValueError(
                        "Weekly schedules cannot have monthly or yearly date settings."
                    )

            elif self.frequency == "monthly":

                if self.day_of_month is None:
                    raise ValueError(
                        "Monthly schedules require a day of the month."
                    )

                if any([
                    self.weekday is not None,
                    self.month_of_year is not None,
                ]):
                    raise ValueError(
                        "Monthly schedules only require a day of the month."
                    )

            elif self.frequency == "yearly":

                if (
                    self.day_of_month is None
                    or self.month_of_year is None
                ):
                    raise ValueError(
                        "Yearly schedules require a month and day."
                    )

                if self.weekday is not None:
                    raise ValueError(
                        "Yearly schedules cannot have a weekday."
                    )

        return self


class PayScheduleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    user_id: UUID

    mode: str
    frequency: str | None

    execution_time: time
    timezone: str

    weekday: int | None
    day_of_month: int | None
    month_of_year: int | None

    is_active: bool

    next_execution_at: datetime | None
    last_execution_at: datetime | None

    created_at: datetime
    updated_at: datetime
