
import hmac
import logging

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import FLUTTERWAVE_WEBHOOK_SECRET_HASH
from app.dependencies import get_db, get_current_user
from app.models.user import User
from app.schemas.payment import TemporaryDepositRequest

from app.services.deposit_service import (
    DepositService,
    DepositServiceError
)

from app.services.flutterwave_service import FlutterwaveError


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/payments",
    tags=["Payments"]
)


@router.post("/deposits/temporary")
async def create_temporary_deposit(
    request: TemporaryDepositRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Create a temporary Flutterwave bank-transfer deposit.

    The authenticated user's wallet is credited only after
    the payment has been verified through the webhook flow.
    """

    try:
        service = DepositService()

        result = await service.create_temporary_deposit(
            db=db,
            user_id=current_user.id,
            amount=request.amount,
            email=current_user.email,
            fullname=current_user.full_name,
            phone_number=current_user.phone_number
        )

        return result

    except DepositServiceError as exc:
        logger.warning(
            "Temporary deposit creation failed for user %s: %s",
            current_user.id,
            str(exc)
        )

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc)
        ) from exc

    except FlutterwaveError as exc:
        logger.exception(
            "Flutterwave temporary deposit creation failed for user %s.",
            current_user.id
        )

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to create bank transfer details. Please try again."
        ) from exc

    except Exception as exc:
        logger.exception(
            "Unexpected temporary deposit error for user %s.",
            current_user.id
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to create your deposit."
        ) from exc


@router.post("/flutterwave/webhook")
async def flutterwave_webhook(
    payload: dict,
    db: Session = Depends(get_db),
    signature: str | None = Header(
        default=None,
        alias="verif-hash"
    )
):

    if not FLUTTERWAVE_WEBHOOK_SECRET_HASH:
        logger.error("Flutterwave webhook secret hash is not configured.")

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Webhook is not configured."
        )

    if (
        not signature
        or not hmac.compare_digest(
            signature,
            FLUTTERWAVE_WEBHOOK_SECRET_HASH
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature."
        )

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook payload."
        )

    event = payload.get("event")

    if event != "charge.completed":
        return {
            "status": "ignored",
            "message": "Event is not handled."
        }

    data = payload.get("data")

    if not isinstance(data, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid transaction data."
        )

    transaction_id = data.get("id")
    tx_ref = data.get("tx_ref")

    if (
        isinstance(transaction_id, bool)
        or not isinstance(transaction_id, int)
        or transaction_id <= 0
        or not isinstance(tx_ref, str)
        or not tx_ref
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid transaction reference or ID."
        )

    try:
        service = DepositService()

        result = await service.process_payment(
            db=db,
            transaction_id=transaction_id,
            webhook_tx_ref=tx_ref
        )

        return result

    except (DepositServiceError, FlutterwaveError) as exc:
        logger.exception(
            "Flutterwave deposit processing failed."
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Deposit processing failed. Please retry."
        ) from exc

    except Exception as exc:
        logger.exception(
            "Unexpected Flutterwave webhook error."
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to process payment notification."
        ) from exc
