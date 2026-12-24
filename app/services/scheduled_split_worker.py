import asyncio
import logging

from datetime import datetime, timezone

from sqlalchemy import select

from app.database import SessionLocal
from app.models.split_run import SplitRun
from app.models.transaction import Transaction
from app.services.split_service import SplitService


logger = logging.getLogger(__name__)

SCHEDULE_CHECK_INTERVAL = 60

# Preserve historical pending transactions.
RECONCILIATION_START = datetime(
    2026, 12, 24, 6, 22, 27,
    tzinfo=timezone.utc
)


async def scheduled_split_worker():
    print(
        "PaySplit scheduled deposit and payout reconciliation worker started.",
        flush=True
    )

    while True:
        db = SessionLocal()

        try:
            service = SplitService()

            # 1. Process deposits whose scheduled execution time is due.
            scheduled_result = (
                await service.execute_due_scheduled_deposits(db=db)
            )

            if (
                scheduled_result.get("claimed")
                or scheduled_result.get("synced")
            ):
                logger.info(
                    "Scheduled deposit worker result: %s",
                    scheduled_result
                )

            # 2. Find users with outstanding payouts created
            # after the historical-record protection cutoff.
            user_ids = db.scalars(
                select(SplitRun.user_id)
                .join(
                    Transaction,
                    Transaction.split_run_id == SplitRun.id
                )
                .where(
                    Transaction.reservation_status == "reserved",
                    Transaction.created_at >= RECONCILIATION_START
                )
                .distinct()
            ).all()

            # 3. Reconcile existing transfers only.
            # Never submit a new transfer from this worker.
            for user_id in user_ids:
                try:
                    result = (
                        await service.reconcile_pending_transfers(
                            db=db,
                            user_id=user_id,
                            created_after=RECONCILIATION_START
                        )
                    )

                    if result.get("checked"):
                        logger.info(
                            "Automatic payout reconciliation: "
                            "user=%s result=%s",
                            user_id,
                            result
                        )

                except Exception:
                    db.rollback()

                    logger.exception(
                        "Automatic payout reconciliation failed "
                        "for user %s",
                        user_id
                    )

        except asyncio.CancelledError:
            raise

        except Exception:
            logger.exception(
                "PaySplit background worker encountered an error."
            )

        finally:
            db.close()

        await asyncio.sleep(SCHEDULE_CHECK_INTERVAL)