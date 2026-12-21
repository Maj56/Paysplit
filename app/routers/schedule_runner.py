
import os
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from app.dependencies import get_db
from app.services.split_service import SplitService


router = APIRouter(
    prefix="/internal/scheduler",
    tags=["Scheduled Split Runner"],
)


@router.post("/run")
async def run_scheduled_splits(
    batch_size: int = Query(default=50, ge=1, le=200),
    runner_secret: str | None = Header(
        default=None,
        alias="X-Schedule-Runner-Secret",
    ),
    db: Session = Depends(get_db),
):
    configured_secret = os.getenv("SCHEDULE_RUNNER_SECRET")

    if not configured_secret:
        raise HTTPException(
            status_code=503,
            detail="Scheduled runner is not configured.",
        )

    if (
        not runner_secret
        or not secrets.compare_digest(
            runner_secret,
            configured_secret,
        )
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid scheduler authorization.",
        )

    service = SplitService()

    return await service.execute_due_scheduled_deposits(
        db=db,
        batch_size=batch_size,
    )
