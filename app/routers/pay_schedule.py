
import calendar
import logging

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, status

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.dependencies import get_db, get_current_user

from app.models.user import User
from app.models.pay_schedule import PaySchedule

from app.schemas.pay_schedule import (
    PayScheduleUpdate,
    PayScheduleResponse,
)


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/api/v1/pay-schedule",
    tags=["Pay Schedule"],
)


def calculate_next_execution(
    payload: PayScheduleUpdate,
    now: datetime | None = None,
) -> datetime | None:

    if payload.mode != "scheduled":
        return None

    tz = ZoneInfo(payload.timezone)

    if now is None:
        now = datetime.now(timezone.utc)

    local_now = now.astimezone(tz)

    execution_time = payload.execution_time

    def make_candidate(
        year: int,
        month: int,
        day: int,
    ) -> datetime:

        candidate = datetime(
            year,
            month,
            day,
            execution_time.hour,
            execution_time.minute,
            execution_time.second,
            execution_time.microsecond,
            tzinfo=tz,
        )

        return candidate

    if payload.frequency == "daily":

        candidate_date = local_now.date()

        candidate = make_candidate(
            candidate_date.year,
            candidate_date.month,
            candidate_date.day,
        )

        if candidate <= local_now:
            candidate += timedelta(days=1)

        return candidate.astimezone(timezone.utc)

    if payload.frequency == "weekly":

        days_ahead = (
            payload.weekday - local_now.weekday()
        ) % 7

        candidate_date = (
            local_now.date() + timedelta(days=days_ahead)
        )

        candidate = make_candidate(
            candidate_date.year,
            candidate_date.month,
            candidate_date.day,
        )

        if candidate <= local_now:
            candidate += timedelta(days=7)

        return candidate.astimezone(timezone.utc)

    if payload.frequency == "monthly":

        year = local_now.year
        month = local_now.month

        while True:

            last_day = calendar.monthrange(year, month)[1]

            day = min(payload.day_of_month, last_day)

            candidate = make_candidate(year, month, day)

            if candidate > local_now:
                return candidate.astimezone(timezone.utc)

            if month == 12:
                year += 1
                month = 1
            else:
                month += 1

    if payload.frequency == "yearly":

        year = local_now.year

        while True:

            last_day = calendar.monthrange(
                year,
                payload.month_of_year,
            )[1]

            day = min(payload.day_of_month, last_day)

            candidate = make_candidate(
                year,
                payload.month_of_year,
                day,
            )

            if candidate > local_now:
                return candidate.astimezone(timezone.utc)

            year += 1

    return None


@router.get(
    "",
    response_model=PayScheduleResponse,
    status_code=status.HTTP_200_OK,
)
def get_pay_schedule(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    schedule = db.scalar(
        select(PaySchedule).where(
            PaySchedule.user_id == current_user.id
        )
    )

    if schedule is not None:
        return schedule

    schedule = PaySchedule(
        user_id=current_user.id,
        mode="immediate",
        frequency=None,
        execution_time=time(17, 0),
        timezone="Africa/Lagos",
        is_active=True,
    )

    try:
        db.add(schedule)
        db.commit()
        db.refresh(schedule)

        return schedule

    except IntegrityError:

        db.rollback()

        # Another request may have created the user's
        # schedule at the same time.
        schedule = db.scalar(
            select(PaySchedule).where(
                PaySchedule.user_id == current_user.id
            )
        )

        if schedule is not None:
            return schedule

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve pay schedule.",
        )


@router.put(
    "",
    response_model=PayScheduleResponse,
    status_code=status.HTTP_200_OK,
)
def update_pay_schedule(
    payload: PayScheduleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):

    schedule = db.scalar(
        select(PaySchedule).where(
            PaySchedule.user_id == current_user.id
        )
    )

    next_execution = calculate_next_execution(payload)

    if schedule is None:

        schedule = PaySchedule(
            user_id=current_user.id,
            mode=payload.mode,
            frequency=payload.frequency,
            execution_time=payload.execution_time,
            timezone=payload.timezone,
            weekday=payload.weekday,
            day_of_month=payload.day_of_month,
            month_of_year=payload.month_of_year,
            is_active=True,
            next_execution_at=next_execution,
        )

        db.add(schedule)

    else:

        schedule.mode = payload.mode
        schedule.frequency = payload.frequency
        schedule.execution_time = payload.execution_time
        schedule.timezone = payload.timezone

        schedule.weekday = payload.weekday
        schedule.day_of_month = payload.day_of_month
        schedule.month_of_year = payload.month_of_year

        schedule.is_active = True
        schedule.next_execution_at = next_execution

    try:

        db.commit()
        db.refresh(schedule)

        return schedule

    except IntegrityError as exc:

        db.rollback()

        logger.exception(
            "Unable to save pay schedule for user %s",
            current_user.id,
        )

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Pay schedule could not be saved. Please retry.",
        ) from exc

    except Exception:

        db.rollback()

        logger.exception(
            "Pay schedule update failed for user %s",
            current_user.id,
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update pay schedule.",
        )
