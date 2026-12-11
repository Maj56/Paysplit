
from uuid import UUID
from decimal import Decimal

from pydantic import BaseModel, Field

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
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
    SplitRuleResponse
)

from app.services.split_service import (
    SplitService,
    SplitServiceError
)


router = APIRouter(
    prefix="/api/v1/split-rules",
    tags=["Split Rules"]
)


class ManualSplitRequest(BaseModel):
    amount: Decimal = Field(gt=0)
    source_reference: str = Field(min_length=1, max_length=150)


def require_verified_kyc(current_user: User):
    if current_user.kyc_status != "verified":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Complete and pass BVN or NIN verification before managing split rules."
        )


def get_owned_split_rule(
    rule_id: UUID,
    user_id: UUID,
    db: Session
):
    statement = select(SplitRule).where(
        SplitRule.id == rule_id,
        SplitRule.user_id == user_id
    )

    split_rule = db.scalar(statement)

    if split_rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Split rule not found"
        )

    return split_rule


def validate_allocation(
    allocation_type: str,
    amount: Decimal
):
    if amount <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Allocation amount must be greater than zero."
        )

    if (
        allocation_type == "percentage"
        and amount > Decimal("100")
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Percentage allocation cannot exceed 100."
        )


def validate_update_values(updates: dict):
    for field, value in updates.items():
        if value is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"{field} cannot be null."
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

    wallet = db.scalar(
        select(Wallet).where(
            Wallet.user_id == current_user.id,
            Wallet.currency == "NGN"
        ).order_by(
            Wallet.created_at.asc()
        ).limit(1)
    )

    if wallet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Main wallet not found."
        )

    if payload.amount > Decimal(str(wallet.balance)):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Insufficient wallet balance."
        )

    try:
        result = await SplitService().execute_split(
            db=db,
            user_id=current_user.id,
            source_reference=payload.source_reference,
            total_amount=payload.amount
        )

        return result

    except SplitServiceError as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc)
        ) from exc

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Split execution failed."
        ) from exc


@router.post(
    "",
    response_model=SplitRuleResponse,
    status_code=status.HTTP_201_CREATED
)
def create_split_rule(
    payload: SplitRuleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    if payload.wallet_id is not None:
        destination = db.scalar(
            select(Wallet).where(
                Wallet.id == payload.wallet_id,
                Wallet.user_id == current_user.id
            )
        )

        if destination is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Wallet not found"
            )

    else:
        destination = db.scalar(
            select(Beneficiary).where(
                Beneficiary.id == payload.beneficiary_id,
                Beneficiary.user_id == current_user.id
            )
        )

        if destination is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Beneficiary not found"
            )

    validate_allocation(
        payload.allocation_type,
        payload.amount
    )

    split_rule = SplitRule(
        name=payload.name,
        allocation_type=payload.allocation_type,
        amount=payload.amount,
        priority=payload.priority,
        is_active=payload.is_active,
        wallet_id=payload.wallet_id,
        beneficiary_id=payload.beneficiary_id,
        user_id=current_user.id
    )

    try:
        db.add(split_rule)
        db.commit()
        db.refresh(split_rule)

    except IntegrityError as error:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to create split rule."
        ) from error

    return split_rule


@router.get(
    "",
    response_model=list[SplitRuleResponse]
)
def get_my_split_rules(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    statement = (
        select(SplitRule)
        .where(SplitRule.user_id == current_user.id)
        .order_by(
            SplitRule.priority.asc(),
            SplitRule.created_at.asc()
        )
    )

    return db.scalars(statement).all()


@router.get(
    "/{rule_id}",
    response_model=SplitRuleResponse
)
def get_split_rule(
    rule_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    return get_owned_split_rule(
        rule_id,
        current_user.id,
        db
    )


@router.patch(
    "/{rule_id}",
    response_model=SplitRuleResponse
)
def update_split_rule(
    rule_id: UUID,
    payload: SplitRuleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    split_rule = get_owned_split_rule(
        rule_id,
        current_user.id,
        db
    )

    updates = payload.model_dump(
        exclude_unset=True
    )

    if not updates:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No update fields were provided."
        )

    validate_update_values(updates)

    new_allocation_type = updates.get(
        "allocation_type",
        split_rule.allocation_type
    )

    new_amount = updates.get(
        "amount",
        split_rule.amount
    )

    validate_allocation(
        new_allocation_type,
        new_amount
    )

    for field, value in updates.items():
        setattr(split_rule, field, value)

    try:
        db.commit()
        db.refresh(split_rule)

    except IntegrityError as error:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to update split rule."
        ) from error

    return split_rule


@router.delete(
    "/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_split_rule(
    rule_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    split_rule = get_owned_split_rule(
        rule_id,
        current_user.id,
        db
    )

    db.delete(split_rule)
    db.commit()

    return None
