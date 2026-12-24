from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.dependencies import get_db, get_current_user

from app.models.user import User
from app.models.wallet import Wallet
from app.models.ledger_account import LedgerAccount

from app.schemas.auth import (
    RegisterRequest,
    RegisterResponse,
    EmailOTPVerifyRequest,
    EmailOTPResendRequest,
    EmailOTPResponse,
    PasswordResetRequest,
    PasswordResetConfirmRequest,
    UserResponse,
    LoginRequest,
    TokenResponse
)

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token
)

from app.services.email_verification_service import (
    EmailVerificationService,
    EmailVerificationError
)

from app.services.password_reset_service import (
    PasswordResetService,
    PasswordResetError
)


router = APIRouter(
    prefix="/api/v1/auth",
    tags=["Authentication"]
)


def normalize_email(email: str) -> str:
    return str(email).strip().lower()


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED
)
async def register_user(
    payload: RegisterRequest,
    db: Session = Depends(get_db)
):
    email = normalize_email(payload.email)

    existing_user = db.scalar(
        select(User).where(User.email == email)
    )

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists."
        )

    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        is_email_verified=False,
        kyc_status="not_started"
    )

    try:
        db.add(user)
        db.flush()

        wallet = Wallet(
            user_id=user.id,
            name="Main Wallet",
            balance=0,
            currency="NGN",
            is_main=True
        )

        db.add(wallet)
        db.flush()

        ledger_account = LedgerAccount(
            user_id=user.id,
            wallet_id=wallet.id,
            name="Main Wallet Ledger",
            account_type="wallet",
            normal_balance="credit",
            balance_kobo=0,
            currency="NGN"
        )

        db.add(ledger_account)
        db.commit()
        db.refresh(user)

    except IntegrityError as error:
        db.rollback()

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists."
        ) from error

    except Exception:
        db.rollback()
        raise

    try:
        service = EmailVerificationService(db)
        await service.send_otp(user)

    except EmailVerificationError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Your account was created, but the verification email "
                "could not be sent. Please request another OTP."
            )
        ) from error

    return {
        "message": (
            "Registration successful. A verification OTP "
            "has been sent to your email."
        ),
        "user_id": user.id,
        "email": user.email,
        "email_verified": user.is_email_verified
    }


@router.post(
    "/verify-email",
    response_model=EmailOTPResponse
)
def verify_email(
    payload: EmailOTPVerifyRequest,
    db: Session = Depends(get_db)
):
    email = normalize_email(payload.email)

    user = db.scalar(
        select(User).where(User.email == email)
    )

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Verification request not found."
        )

    service = EmailVerificationService(db)

    try:
        service.verify_otp(
            user=user,
            otp=payload.otp
        )

    except EmailVerificationError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error)
        ) from error

    return {
        "message": "Email address verified successfully."
    }


@router.post(
    "/resend-email-otp",
    response_model=EmailOTPResponse
)
async def resend_email_otp(
    payload: EmailOTPResendRequest,
    db: Session = Depends(get_db)
):
    email = normalize_email(payload.email)

    user = db.scalar(
        select(User).where(User.email == email)
    )

    generic_response = {
        "message": (
            "If an unverified account exists for this email, "
            "a verification OTP will be sent."
        )
    }

    if user is None or user.is_email_verified:
        return generic_response

    service = EmailVerificationService(db)

    try:
        await service.send_otp(user)

    except EmailVerificationError:
        return generic_response

    return generic_response


@router.post(
    "/password-reset/request",
    response_model=EmailOTPResponse
)
async def request_password_reset(
    payload: PasswordResetRequest,
    db: Session = Depends(get_db)
):
    service = PasswordResetService(db)

    return await service.request_reset(
        email=normalize_email(payload.email)
    )


@router.post(
    "/password-reset/confirm",
    response_model=EmailOTPResponse
)
def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    db: Session = Depends(get_db)
):
    service = PasswordResetService(db)

    try:
        return service.confirm_reset(
            email=normalize_email(payload.email),
            otp=payload.otp,
            new_password=payload.new_password
        )

    except PasswordResetError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error)
        ) from error


@router.post(
    "/login",
    response_model=TokenResponse
)
def login_user(
    payload: LoginRequest,
    db: Session = Depends(get_db)
):
    email = normalize_email(payload.email)

    user = db.scalar(
        select(User).where(User.email == email)
    )

    if user is None or not verify_password(
        payload.password,
        user.password_hash
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    if not user.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Verify your email address before logging in."
        )

    access_token = create_access_token(
        user_id=str(user.id),
        token_version=user.token_version
    )

    return {
        "access_token": access_token,
        "token_type": "bearer"
    }


@router.get(
    "/me",
    response_model=UserResponse
)
def get_my_profile(
    current_user: User = Depends(get_current_user)
):
    return current_user