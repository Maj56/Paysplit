import hashlib
import hmac
import logging
import secrets

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import SECRET_KEY
from app.core.security import hash_password, verify_password
from app.models.user import User
from app.models.password_reset import PasswordReset
from app.services.email_service import EmailService, EmailServiceError


logger = logging.getLogger(__name__)


class PasswordResetError(Exception):
    pass


class PasswordResetService:

    OTP_EXPIRY_MINUTES = 5
    MAX_ATTEMPTS = 5
    MAX_REQUESTS = 3
    REQUEST_WINDOW_MINUTES = 15

    GENERIC_RESPONSE = {
        "message": (
            "If an eligible account exists for this email, "
            "a password reset code will be sent."
        )
    }

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def hash_otp(otp: str) -> str:
        return hmac.new(
            SECRET_KEY.encode(),
            otp.encode(),
            hashlib.sha256
        ).hexdigest()

    async def request_reset(self, email: str) -> dict:
        email = str(email).strip().lower()

        user = self.db.scalar(
            select(User)
            .where(User.email == email)
            .with_for_update()
        )

        if (
            user is None
            or not user.is_active
            or not user.is_email_verified
        ):
            return self.GENERIC_RESPONSE.copy()

        now = datetime.now(timezone.utc)
        window_start = now - timedelta(
            minutes=self.REQUEST_WINDOW_MINUTES
        )

        recent_requests = self.db.scalar(
            select(func.count(PasswordReset.id)).where(
                PasswordReset.user_id == user.id,
                PasswordReset.created_at >= window_start
            )
        ) or 0

        if recent_requests >= self.MAX_REQUESTS:
            return self.GENERIC_RESPONSE.copy()

        previous_requests = self.db.scalars(
            select(PasswordReset)
            .where(
                PasswordReset.user_id == user.id,
                PasswordReset.status == "pending"
            )
            .with_for_update()
        ).all()

        for previous in previous_requests:
            previous.status = "superseded"

        otp = f"{secrets.randbelow(1000000):06d}"

        reset_request = PasswordReset(
            user_id=user.id,
            otp_hash=self.hash_otp(otp),
            status="pending",
            attempts=0,
            expires_at=now + timedelta(
                minutes=self.OTP_EXPIRY_MINUTES
            )
        )

        self.db.add(reset_request)

        try:
            self.db.commit()
            self.db.refresh(reset_request)

        except IntegrityError as exc:
            self.db.rollback()
            logger.exception("Could not create password reset request.")
            return self.GENERIC_RESPONSE.copy()

        try:
            email_service = EmailService()

            await email_service.send_email(
                recipient=user.email,
                subject="Your PaySplit Password Reset Code",
                html_content=f"""
                    <html>
                        <body>
                            <h2>PaySplit Password Reset</h2>
                            <p>Use this code to reset your password:</p>
                            <h1>{otp}</h1>
                            <p>This code expires in 5 minutes.</p>
                            <p>
                                If you did not request a password reset,
                                ignore this email.
                            </p>
                        </body>
                    </html>
                """,
                text_content=(
                    f"Your PaySplit password reset code is {otp}. "
                    "It expires in 5 minutes. "
                    "If you did not request this, ignore this email."
                )
            )

        except EmailServiceError:
            logger.exception(
                "Password reset email could not be sent."
            )

            try:
                reset_request = self.db.scalar(
                    select(PasswordReset)
                    .where(PasswordReset.id == reset_request.id)
                    .with_for_update()
                )

                if reset_request and reset_request.status == "pending":
                    reset_request.status = "failed"
                    self.db.commit()

            except Exception:
                self.db.rollback()
                logger.exception(
                    "Could not mark failed password reset request."
                )

        return self.GENERIC_RESPONSE.copy()

    def confirm_reset(
        self,
        email: str,
        otp: str,
        new_password: str
    ) -> dict:
        email = str(email).strip().lower()

        user = self.db.scalar(
            select(User)
            .where(User.email == email)
            .with_for_update()
        )

        if user is None or not user.is_active:
            raise PasswordResetError(
                "Invalid or expired password reset code."
            )

        reset_request = self.db.scalar(
            select(PasswordReset)
            .where(
                PasswordReset.user_id == user.id,
                PasswordReset.status == "pending"
            )
            .with_for_update()
        )

        if reset_request is None:
            raise PasswordResetError(
                "Invalid or expired password reset code."
            )

        now = datetime.now(timezone.utc)

        if reset_request.expires_at <= now:
            reset_request.status = "expired"
            self.db.commit()

            raise PasswordResetError(
                "Invalid or expired password reset code."
            )

        if reset_request.attempts >= self.MAX_ATTEMPTS:
            reset_request.status = "failed"
            self.db.commit()

            raise PasswordResetError(
                "Invalid or expired password reset code."
            )

        submitted_hash = self.hash_otp(otp)

        if not hmac.compare_digest(
            submitted_hash,
            reset_request.otp_hash
        ):
            reset_request.attempts += 1

            if reset_request.attempts >= self.MAX_ATTEMPTS:
                reset_request.status = "failed"

            self.db.commit()

            raise PasswordResetError(
                "Invalid or expired password reset code."
            )

        if verify_password(new_password, user.password_hash):
            raise PasswordResetError(
                "Your new password must be different from your current password."
            )

        user.password_hash = hash_password(new_password)

        # Invalidate all previously issued access tokens.
        user.token_version += 1

        reset_request.status = "used"

        self.db.commit()

        return {
            "message": "Your password has been reset successfully."
        }
