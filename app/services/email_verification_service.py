
import hashlib
import hmac
import secrets

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import SECRET_KEY
from app.models.user import User
from app.models.email_verification import EmailVerification

from app.services.email_service import (
    EmailService,
    EmailServiceError
)


class EmailVerificationError(Exception):
    pass


class EmailVerificationService:

    OTP_EXPIRY_MINUTES = 5
    MAX_ATTEMPTS = 5

    MAX_OTP_REQUESTS = 3
    OTP_REQUEST_WINDOW_MINUTES = 15

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def hash_otp(otp: str) -> str:
        return hmac.new(
            SECRET_KEY.encode(),
            otp.encode(),
            hashlib.sha256
        ).hexdigest()

    async def send_otp(self, user: User):

        locked_user = self.db.scalar(
            select(User)
            .where(User.id == user.id)
            .with_for_update()
        )

        if locked_user is None:
            raise EmailVerificationError("User not found.")

        if locked_user.is_email_verified:
            raise EmailVerificationError(
                "Your email address is already verified."
            )

        now = datetime.now(timezone.utc)

        request_window_start = now - timedelta(
            minutes=self.OTP_REQUEST_WINDOW_MINUTES
        )

        recent_requests = self.db.scalar(
            select(func.count(EmailVerification.id)).where(
                EmailVerification.user_id == locked_user.id,
                EmailVerification.created_at >= request_window_start
            )
        ) or 0

        if recent_requests >= self.MAX_OTP_REQUESTS:
            self.db.rollback()

            raise EmailVerificationError(
                "Too many OTP requests. Please try again later."
            )

        otp = f"{secrets.randbelow(1000000):06d}"

        # Supersede previous pending OTP requests.
        previous_requests = self.db.scalars(
            select(EmailVerification)
            .where(
                EmailVerification.user_id == locked_user.id,
                EmailVerification.status == "pending"
            )
            .with_for_update()
        ).all()

        for previous in previous_requests:
            previous.status = "superseded"

        # Create the new verification record.
        verification = EmailVerification(
            user_id=locked_user.id,
            otp_hash=self.hash_otp(otp),
            status="pending",
            attempts=0,
            expires_at=now + timedelta(
                minutes=self.OTP_EXPIRY_MINUTES
            )
        )

        self.db.add(verification)

        try:
            # Save the OTP record before sending the email.
            self.db.commit()
            self.db.refresh(verification)

        except IntegrityError as exc:
            self.db.rollback()

            raise EmailVerificationError(
                "Could not create verification request. Please try again."
            ) from exc

        # Send the OTP after the database record is safely saved.
        try:
            email_service = EmailService()

            await email_service.send_otp(
                locked_user.email,
                otp
            )

        except EmailServiceError as exc:

            verification = self.db.scalar(
                select(EmailVerification)
                .where(EmailVerification.id == verification.id)
                .with_for_update()
            )

            if verification and verification.status == "pending":
                verification.status = "failed"
                self.db.commit()

            raise EmailVerificationError(
                "Unable to send verification email. Please try again."
            ) from exc

        return verification

    def verify_otp(
        self,
        user: User,
        otp: str
    ):

        locked_user = self.db.scalar(
            select(User)
            .where(User.id == user.id)
            .with_for_update()
        )

        if locked_user is None:
            raise EmailVerificationError("User not found.")

        if locked_user.is_email_verified:
            raise EmailVerificationError(
                "Your email address is already verified."
            )

        verification = self.db.scalar(
            select(EmailVerification)
            .where(
                EmailVerification.user_id == locked_user.id,
                EmailVerification.status == "pending"
            )
            .with_for_update()
        )

        if verification is None:
            raise EmailVerificationError(
                "No active email verification request was found."
            )

        now = datetime.now(timezone.utc)

        if verification.expires_at <= now:
            verification.status = "expired"
            self.db.commit()

            raise EmailVerificationError(
                "Your OTP has expired. Request a new one."
            )

        if verification.attempts >= self.MAX_ATTEMPTS:
            verification.status = "failed"
            self.db.commit()

            raise EmailVerificationError(
                "Maximum verification attempts exceeded."
            )

        submitted_hash = self.hash_otp(otp)

        if not hmac.compare_digest(
            submitted_hash,
            verification.otp_hash
        ):
            verification.attempts += 1

            if verification.attempts >= self.MAX_ATTEMPTS:
                verification.status = "failed"

            self.db.commit()

            raise EmailVerificationError("Incorrect OTP.")

        verification.status = "verified"
        locked_user.is_email_verified = True

        try:
            self.db.commit()
            self.db.refresh(locked_user)

        except IntegrityError as exc:
            self.db.rollback()

            raise EmailVerificationError(
                "Could not complete email verification."
            ) from exc

        return locked_user
