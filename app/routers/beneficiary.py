
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status
)

from app.services.flutterwave_bank_service import (
    find_flutterwave_bank_code,
    FlutterwaveBankError,
)

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.dependencies import get_db, get_current_user

from app.models.user import User
from app.models.beneficiary import Beneficiary

from app.schemas.beneficiary import (
    BeneficiaryCreate,
    BeneficiaryUpdate,
    BeneficiaryResponse,
    AccountVerificationRequest
)

from app.services.bank_service import (
    resolve_bank_account,
    PaystackAPIError
)


router = APIRouter(
    prefix="/api/v1/beneficiaries",
    tags=["Beneficiaries"]
)


def require_verified_kyc(current_user: User):
    if current_user.kyc_status != "verified":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Complete and pass BVN or NIN verification before using beneficiary services."
        )


def format_beneficiary(beneficiary: Beneficiary) -> dict:
    return {
        "id": beneficiary.id,
        "name": beneficiary.name,
        "bank_name": beneficiary.bank_name,
        "account_number_masked": (
            "*" * 6 + beneficiary.account_number[-4:]
        ),
        "account_name": beneficiary.account_name,
        "created_at": beneficiary.created_at
    }


@router.post(
    "",
    response_model=BeneficiaryResponse,
    status_code=status.HTTP_201_CREATED
)
async def create_beneficiary(
    payload: BeneficiaryCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    try:
        verified_account = await resolve_bank_account(
            bank_name=payload.bank_name,
            account_number=payload.account_number
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error)
        ) from error

    except PaystackAPIError as error:
        message = str(error)

        if "limit exceeded" in message.lower():
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=message
            ) from error

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=message
        ) from error

    try:
        flutterwave_bank_code = await find_flutterwave_bank_code(
            verified_account["bank_name"]
        )

    except FlutterwaveBankError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=(
                "Unable to verify this bank with Flutterwave. "
                "Please try again later."
            )
        ) from error

    beneficiary = Beneficiary(
        name=payload.name,
        bank_name=verified_account["bank_name"],
        account_number=verified_account["account_number"],
        account_name=verified_account["account_name"],
        bank_code=verified_account["bank_code"],
        user_id=current_user.id,
        flutterwave_bank_code=flutterwave_bank_code,
    )

    try:
        db.add(beneficiary)
        db.commit()
        db.refresh(beneficiary)

    except Exception as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to save beneficiary"
        ) from error

    return format_beneficiary(beneficiary)


@router.get(
    "",
    response_model=list[BeneficiaryResponse]
)
def get_my_beneficiaries(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    statement = select(Beneficiary).where(
        Beneficiary.user_id == current_user.id
    )

    beneficiaries = db.scalars(statement).all()

    return [
        format_beneficiary(item)
        for item in beneficiaries
    ]


@router.get(
    "/{beneficiary_id}",
    response_model=BeneficiaryResponse
)
def get_beneficiary(
    beneficiary_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    statement = select(Beneficiary).where(
        Beneficiary.id == beneficiary_id,
        Beneficiary.user_id == current_user.id
    )

    beneficiary = db.scalar(statement)

    if beneficiary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Beneficiary not found"
        )

    return format_beneficiary(beneficiary)




@router.post("/verify-account")
async def verify_beneficiary_account(
    account_data: AccountVerificationRequest,
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    try:
        account = await resolve_bank_account(
            bank_name=account_data.bank_name,
            account_number=account_data.account_number
        )

    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error)
        ) from error

    except PaystackAPIError as error:
        message = str(error)

        if "limit exceeded" in message.lower():
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=message
            ) from error

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=message
        ) from error

    account_number = account["account_number"]

    return {
        "message": "Bank account verified successfully",
        "bank_name": account["bank_name"],
        "account_number_masked": (
            "*" * 6 + account_number[-4:]
        ),
        "account_name": account["account_name"]
    }





@router.patch(
    "/{beneficiary_id}",
    response_model=BeneficiaryResponse
)
def update_beneficiary(
    beneficiary_id: UUID,
    payload: BeneficiaryUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    statement = select(Beneficiary).where(
        Beneficiary.id == beneficiary_id,
        Beneficiary.user_id == current_user.id
    )

    beneficiary = db.scalar(statement)

    if beneficiary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Beneficiary not found"
        )

    update_data = payload.model_dump(exclude_unset=True)

    if not update_data or update_data.get("name") is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide a valid beneficiary name to update"
        )

    for field, value in update_data.items():
        setattr(beneficiary, field, value)

    try:
        db.commit()
        db.refresh(beneficiary)

    except Exception as error:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to update beneficiary"
        ) from error

    return format_beneficiary(beneficiary)


@router.delete(
    "/{beneficiary_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
def delete_beneficiary(
    beneficiary_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    statement = select(Beneficiary).where(
        Beneficiary.id == beneficiary_id,
        Beneficiary.user_id == current_user.id
    )

    beneficiary = db.scalar(statement)

    if beneficiary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Beneficiary not found"
        )

    try:
        db.delete(beneficiary)
        db.commit()

    except IntegrityError as error:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "This beneficiary is being used by another "
                "financial record and cannot be deleted"
            )
        ) from error

    return None
