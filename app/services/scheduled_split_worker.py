import asyncio
import logging

from app.database import SessionLocal
from app.services.split_service import SplitService

logger = logging.getLogger(__name__)

SCHEDULE_CHECK_INTERVAL = 60


async def scheduled_split_worker():
    print("PaySplit scheduled deposit worker started.", flush=True)
    while True:
        db = SessionLocal()

        try:
            result = await SplitService().execute_due_scheduled_deposits(
                db=db
            )

            if result.get("claimed") or result.get("synced"):
                logger.info(
                    "Scheduled deposit worker result: %s",
                    result
                )

        except asyncio.CancelledError:
            raise

        except Exception:
            logger.exception(
                "Scheduled deposit worker encountered an error."
            )

        finally:
            db.close()

        await asyncio.sleep(SCHEDULE_CHECK_INTERVAL)
