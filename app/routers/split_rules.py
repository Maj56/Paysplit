
import logging

from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response,
    status
)

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.dependencies import get_db, get_current_user

from app.models.user import User
from app.models.wallet import Wallet
from app.models.beneficiary import Beneficiary
from app.models.split_rules import SplitRule

from app.schemas.split_rules import (
    SplitRuleCreate,
    SplitRuleUpdate,
    SplitRuleResponse,
    ManualSplitRequest
)

from app.services.split_service import (
    SplitService,
    SplitServiceError
)


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/api/v1/split-rules",
    tags=["Split Rules"]
)


def require_verified_kyc(current_user: User):
    if current_user.kyc_status != "verified":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Complete and pass BVN or NIN verification before using split services."
        )


def validate_destination(
    db: Session,
    user_id: UUID,
    wallet_id: UUID | None,
    beneficiary_id: UUID | None
):
    if wallet_id is not None and beneficiary_id is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A split rule cannot have two destinations."
        )

    if wallet_id is None and beneficiary_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A split rule must have a destination."
        )

    if wallet_id is not None:
        wallet = db.scalar(
            select(Wallet).where(
                Wallet.id == wallet_id,
                Wallet.user_id == user_id,
                Wallet.is_main.is_(True),
                Wallet.currency == "NGN"
            )
        )

        if wallet is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Destination must be your main NGN wallet."
            )

    if beneficiary_id is not None:
        beneficiary = db.scalar(
            select(Beneficiary).where(
                Beneficiary.id == beneficiary_id,
                Beneficiary.user_id == user_id
            )
        )

        if beneficiary is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Beneficiary not found."
            )


@router.post(
    "",
    response_model=SplitRuleResponse,
    status_code=status.HTTP_201_CREATED
)
async def create_split_rule(
    payload: SplitRuleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    validate_destination(
        db=db,
        user_id=current_user.id,
        wallet_id=payload.wallet_id,
        beneficiary_id=payload.beneficiary_id
    )

    rule = SplitRule(
        user_id=current_user.id,
        wallet_id=payload.wallet_id,
        beneficiary_id=payload.beneficiary_id,
        name=payload.name,
        allocation_type=payload.allocation_type,
        amount=payload.amount,
        priority=payload.priority,
        is_active=payload.is_active
    )

    try:
        db.add(rule)
        db.commit()
        db.refresh(rule)

        return rule

    except IntegrityError as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to create split rule."
        ) from exc


@router.get(
    "",
    response_model=list[SplitRuleResponse],
    status_code=status.HTTP_200_OK
)
async def get_split_rules(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    rules = db.scalars(
        select(SplitRule)
        .where(SplitRule.user_id == current_user.id)
        .order_by(
            SplitRule.priority.asc(),
            SplitRule.created_at.asc()
        )
    ).all()

    return rules


@router.get(
    "/{rule_id}",
    response_model=SplitRuleResponse,
    status_code=status.HTTP_200_OK
)
async def get_split_rule(
    rule_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    rule = db.scalar(
        select(SplitRule).where(
            SplitRule.id == rule_id,
            SplitRule.user_id == current_user.id
        )
    )

    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Split rule not found."
        )

    return rule


@router.patch(
    "/{rule_id}",
    response_model=SplitRuleResponse,
    status_code=status.HTTP_200_OK
)
async def update_split_rule(
    rule_id: UUID,
    payload: SplitRuleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    rule = db.scalar(
        select(SplitRule)
        .where(
            SplitRule.id == rule_id,
            SplitRule.user_id == current_user.id
        )
        .with_for_update()
    )

    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Split rule not found."
        )

    updates = payload.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide at least one field to update."
        )

    if any(value is None for value in updates.values()):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Updated fields cannot be null."
        )

    new_allocation_type = updates.get(
        "allocation_type",
        rule.allocation_type
    )

    new_amount = updates.get(
        "amount",
        rule.amount
    )

    if (
        new_allocation_type == "percentage"
        and new_amount > 100
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Percentage allocation cannot exceed 100."
        )

    for field, value in updates.items():
        setattr(rule, field, value)

    try:
        db.commit()
        db.refresh(rule)

        return rule

    except IntegrityError as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to update split rule."
        ) from exc


@router.delete(
    "/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
async def delete_split_rule(
    rule_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    rule = db.scalar(
        select(SplitRule)
        .where(
            SplitRule.id == rule_id,
            SplitRule.user_id == current_user.id
        )
        .with_for_update()
    )

    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Split rule not found."
        )

    db.delete(rule)
    db.commit()

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )


@router.post(
    "/execute",
    status_code=status.HTTP_200_OK
)
async def execute_manual_split(
    payload: ManualSplitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    try:
        return await SplitService().execute_split(
            db=db,
            user_id=current_user.id,
            source_reference=payload.source_reference,
            total_amount=payload.amount
        )

    except SplitServiceError as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc)
        ) from exc

    except Exception as exc:
        db.rollback()
        logger.exception("Manual split execution failed.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Split execution failed."
        ) from exc

@router.post(
    "/reconcile",
    status_code=status.HTTP_200_OK
)
async def reconcile_pending_transfers(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    try:
        return await SplitService().reconcile_pending_transfers(
            db=db,
            user_id=current_user.id
        )

    except Exception as exc:
        db.rollback()

        logger.exception(
            "Pending transfer reconciliation failed."
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to reconcile pending transfers."
        ) from exc