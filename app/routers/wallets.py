
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.dependencies import get_db, get_current_user
from app.models.user import User
from app.models.wallet import Wallet
from app.models.ledger_account import LedgerAccount
from app.schemas.wallet import WalletCreate, WalletResponse


router = APIRouter(
    prefix="/api/v1/wallets",
    tags=["Wallets"]
)


def require_verified_kyc(current_user: User):
    if current_user.kyc_status != "verified":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Complete and pass BVN or NIN verification before accessing wallets."
        )


@router.post(
    "",
    response_model=WalletResponse,
    status_code=status.HTTP_201_CREATED
)
def create_wallet(
    payload: WalletCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    wallet = Wallet(
        name=payload.name,
        currency=payload.currency.upper(),
        user_id=current_user.id
    )

    db.add(wallet)

    try:
        db.flush()

        ledger_account = LedgerAccount(
            user_id=current_user.id,
            wallet_id=wallet.id,
            name=f"{wallet.name} Ledger",
            account_type="wallet",
            normal_balance="credit",
            balance_kobo=0,
            currency=wallet.currency
        )

        db.add(ledger_account)
        db.commit()
        db.refresh(wallet)

    except Exception:
        db.rollback()
        raise

    return wallet


@router.get(
    "",
    response_model=list[WalletResponse]
)
def get_my_wallets(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    statement = select(Wallet).where(
        Wallet.user_id == current_user.id
    )

    wallets = db.scalars(statement).all()

    return wallets


@router.get(
    "/{wallet_id}",
    response_model=WalletResponse
)
def get_wallet(
    wallet_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    require_verified_kyc(current_user)

    statement = select(Wallet).where(
        Wallet.id == wallet_id,
        Wallet.user_id == current_user.id
    )

    wallet = db.scalar(statement)

    if wallet is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Wallet not found"
        )

    return wallet
