
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.dependencies import get_db, get_current_user
from app.models.user import User
from app.models.deposit import Deposit
from app.models.transaction import Transaction
from app.models.split_run import SplitRun


router = APIRouter(
    prefix="/api/v1/transactions",
    tags=["Transactions"]
)


def mask_account_number(value):
    """Hide all but the last four digits of an account number."""
    if not value:
        return None

    value = str(value)

    if len(value) <= 4:
        return value

    return "*" * (len(value) - 4) + value[-4:]


@router.get("/history")
def get_transaction_history(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Return the authenticated user's deposit and payout history.

    Includes pending, successful and failed records.
    """

    # Fetch deposits belonging to the current user.
    deposits = db.scalars(
        select(Deposit)
        .where(Deposit.user_id == current_user.id)
        .order_by(Deposit.created_at.desc())
    ).all()

    # Fetch payouts belonging to the current user.
    payouts = db.execute(
        select(Transaction, SplitRun)
        .join(
            SplitRun,
            Transaction.split_run_id == SplitRun.id
        )
        .where(SplitRun.user_id == current_user.id)
        .order_by(Transaction.created_at.desc())
    ).all()

    history = []

    # Add deposits to history.
    for deposit in deposits:
        history.append({
            "id": str(deposit.id),
            "record_type": "deposit",
            "transaction_type": "deposit",
            "amount": str(deposit.amount),
            "currency": deposit.currency,
            "status": deposit.status,
            "reference": (
                deposit.payment_reference
                or deposit.provider_reference
                or str(deposit.id)
            ),
            "provider": deposit.provider,
            "created_at": deposit.created_at,
            "completed_at": deposit.verified_at
        })

    # Add payouts to history.
    for transaction, split_run in payouts:
        history.append({
            "id": str(transaction.id),
            "record_type": "payout",
            "transaction_type": transaction.transaction_type,
            "amount": str(transaction.amount),
            "currency": transaction.currency,
            "status": transaction.status,
            "reservation_status": transaction.reservation_status,
            "reference": transaction.idempotency_key,
            "provider_reference": transaction.provider_reference,
            "destination": mask_account_number(
                transaction.destination_reference
            ),
            "split_run_id": str(split_run.id),
            "created_at": transaction.created_at,
            "updated_at": transaction.updated_at
        })

    # Combine deposits and payouts into chronological order.
    history.sort(
        key=lambda item: item["created_at"],
        reverse=True
    )

    total = len(history)

    # Apply pagination.
    records = history[offset:offset + limit]

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "transactions": records
    }


@router.get("/receipts/{record_type}/{record_id}")
def get_transaction_receipt(
    record_type: str,
    record_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """
    Generate receipt information for a successful deposit or payout.
    """

    # Deposit receipt.
    if record_type == "deposit":

        record = db.scalar(
            select(Deposit).where(
                Deposit.id == record_id,
                Deposit.user_id == current_user.id
            )
        )

        if record is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Deposit not found."
            )

        if record.status != "successful":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "A receipt is available only for successful deposits."
                )
            )

        return {
            "receipt_number": (
                f"PS-DEP-{record.id.hex.upper()}"
            ),
            "record_type": "deposit",
            "status": record.status,
            "amount": str(record.amount),
            "currency": record.currency,
            "provider": record.provider,
            "provider_reference": record.provider_reference,
            "payment_reference": record.payment_reference,
            "transaction_id": record.provider_transaction_id,
            "issued_at": record.verified_at or record.created_at
        }

    # Payout receipt.
    if record_type == "payout":

        result = db.execute(
            select(Transaction, SplitRun)
            .join(
                SplitRun,
                Transaction.split_run_id == SplitRun.id
            )
            .where(
                Transaction.id == record_id,
                SplitRun.user_id == current_user.id
            )
        ).first()

        if result is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Payout transaction not found."
            )

        transaction, split_run = result

        if transaction.status != "successful":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "A receipt is available only for successful payouts."
                )
            )

        return {
            "receipt_number": (
                f"PS-PAY-{transaction.id.hex.upper()}"
            ),
            "record_type": "payout",
            "status": transaction.status,
            "amount": str(transaction.amount),
            "currency": transaction.currency,
            "transaction_type": transaction.transaction_type,
            "provider_reference": transaction.provider_reference,
            "destination": mask_account_number(
                transaction.destination_reference
            ),
            "split_run_id": str(split_run.id),
            "reference": transaction.idempotency_key,
            "issued_at": transaction.updated_at
        }

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Record type must be 'deposit' or 'payout'."
    )
