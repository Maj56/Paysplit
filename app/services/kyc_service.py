
import hashlib
import hmac
import logging

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import SECRET_KEY

from app.models.user import User
from app.models.kyc_record import KYCRecord
from app.models.dedicated_account import DedicatedAccount

from app.schemas.kyc import (
    KYCSubmitRequest,
    DedicatedAccountProvisionRequest
)

from app.services.ninja_service import (
    NinjaService,
    NinjaAPIError
)

from app.services.flutterwave_service import (
    FlutterwaveService,
    FlutterwaveError
)


logger = logging.getLogger(__name__)


class KYCServiceError(Exception):
    pass


class KYCService:

    def __init__(self, db: Session):
        self.db = db
        self.ninja = NinjaService()

    @staticmethod
    def fingerprint(value: str) -> str:
        return hmac.new(
            SECRET_KEY.encode(),
            value.encode(),
            hashlib.sha256
        ).hexdigest()

    @classmethod
    def identity_fingerprint(cls, identity_number: str) -> str:
        return cls.fingerprint(identity_number)

    @classmethod
    def person_fingerprint(
        cls,
        first_name: str,
        last_name: str,
        date_of_birth
    ) -> str:

        normalized = "|".join([
            first_name.strip().casefold(),
            last_name.strip().casefold(),
            date_of_birth.isoformat()
        ])

        return cls.fingerprint(normalized)

    @staticmethod
    def account_response(
        message: str,
        kyc_status: str,
        account: DedicatedAccount | None = None
    ) -> dict:

        return {
            "message": message,
            "kyc_status": kyc_status,
            "account_status": (
                account.status if account else None
            ),
            "account_number": (
                account.account_number if account else None
            ),
            "account_name": (
                account.account_name if account else None
            ),
            "bank_name": (
                account.bank_name if account else None
            )
        }

    @staticmethod
    def save_account_details(
        account: DedicatedAccount,
        details: dict
    ) -> None:

        account.account_number = details["account_number"]
        account.account_name = (details.get("account_name") or account.account_name)
        account.bank_name = details["bank_name"]
        account.bank_code = details.get("bank_code")

        account.provider_reference = (
            details["provider_reference"]
        )

        account.provider_customer_id = (
            details.get("provider_customer_id")
        )

        account.currency = details.get("currency", "NGN")
        account.status = "active"

    async def submit_kyc(
        self,
        user: User,
        payload: KYCSubmitRequest
    ) -> dict:

        locked_user = self.db.scalar(
            select(User)
            .where(User.id == user.id)
            .with_for_update()
        )

        if locked_user is None:
            self.db.rollback()
            raise KYCServiceError("User not found.")

        if not locked_user.is_email_verified:
            self.db.rollback()
            raise KYCServiceError(
                "Verify your email address before completing KYC."
            )

        if locked_user.kyc_status == "verified":
            self.db.rollback()
            raise KYCServiceError(
                "Your identity has already been verified."
            )

        existing_user_record = self.db.scalar(
            select(KYCRecord)
            .where(KYCRecord.user_id == locked_user.id)
            .limit(1)
        )

        if existing_user_record is not None:
            self.db.rollback()
            raise KYCServiceError(
                "You already have a KYC submission. "
                "Contact support for assistance."
            )

        identity_hash = self.identity_fingerprint(
            payload.identity_number
        )

        person_hash = self.person_fingerprint(
            payload.first_name,
            payload.last_name,
            payload.date_of_birth
        )

        existing_identity = self.db.scalar(
            select(KYCRecord)
            .where(
                KYCRecord.identity_fingerprint == identity_hash
            )
        )

        if existing_identity is not None:
            self.db.rollback()
            raise KYCServiceError(
                "This identity number has already been used."
            )

        existing_person = self.db.scalar(
            select(KYCRecord)
            .where(
                KYCRecord.person_fingerprint == person_hash,
                KYCRecord.identity_type != payload.identity_type,
                KYCRecord.status.in_(
                    ["pending", "verified", "review"]
                )
            )
            .limit(1)
        )

        try:
            ninja_result = await self.ninja.verify_identity(
                identity_type=payload.identity_type,
                identity_number=payload.identity_number,
                first_name=payload.first_name,
                last_name=payload.last_name,
                date_of_birth=payload.date_of_birth
            )

        except NinjaAPIError:
            self.db.rollback()
            raise

        if not ninja_result["found"]:
            self.db.rollback()
            raise KYCServiceError(
                "The submitted identity could not be found."
            )

        verified = ninja_result.get("verified")
        recommendation = ninja_result.get("recommendation")

        if not verified or recommendation == "reject":
            record_status = "rejected"
            user_status = "rejected"

        elif recommendation == "review":
            record_status = "review"
            user_status = "review"

        elif existing_person is not None:
            record_status = "review"
            user_status = "review"

        elif recommendation == "accept":
            record_status = "verified"
            user_status = "verified"

        else:
            self.db.rollback()
            raise KYCServiceError(
                "Ninja returned an unsupported verification result."
            )

        verified_at = (
            datetime.now(timezone.utc)
            if record_status == "verified"
            else None
        )

        record = KYCRecord(
            user_id=locked_user.id,
            identity_type=payload.identity_type,
            identity_fingerprint=identity_hash,
            person_fingerprint=person_hash,
            status=record_status,
            provider="ninja",
            provider_reference=None,
            verified_at=verified_at
        )

        locked_user.kyc_status = user_status
        locked_user.kyc_provider = "ninja"
        locked_user.kyc_reference = None
        locked_user.kyc_verified_at = verified_at

        locked_user.full_name = (
            f"{payload.first_name.strip()} "
            f"{payload.last_name.strip()}"
        )

        locked_user.phone_number = payload.phone_number

        dedicated_account = None

        if record_status == "verified":
            dedicated_account = DedicatedAccount(
                user_id=locked_user.id,
                provider="flutterwave",
                currency="NGN",
                status="pending"
            )

        try:
            self.db.add(record)

            if dedicated_account is not None:
                self.db.add(dedicated_account)

            self.db.commit()

            if dedicated_account is not None:
                self.db.refresh(dedicated_account)

        except IntegrityError as exc:
            self.db.rollback()
            raise KYCServiceError(
                "This identity number has already been registered."
            ) from exc

        if record_status == "review":
            return self.account_response(
                "Your identity submission requires additional review.",
                "review"
            )

        if record_status == "rejected":
            return self.account_response(
                "Identity verification was unsuccessful.",
                "rejected"
            )

        try:
            flutterwave = FlutterwaveService()

            stable_reference = (
                f"paysplit_{dedicated_account.id.hex}"
            )

            account_details = (
                await flutterwave.create_permanent_account(
                    email=locked_user.email,
                    first_name=payload.first_name,
                    last_name=payload.last_name,
                    phone_number=payload.phone_number,
                    identity_type=payload.identity_type,
                    identity_number=payload.identity_number,
                    tx_ref=stable_reference
                )
            )

            self.save_account_details(
                dedicated_account,
                account_details
            )

            self.db.commit()
            self.db.refresh(dedicated_account)

        except Exception:
            self.db.rollback()

            logger.exception(
                "Virtual account creation outcome requires "
                "reconciliation for user %s",
                locked_user.id
            )

            account = self.db.scalar(
                select(DedicatedAccount)
                .where(
                    DedicatedAccount.user_id == locked_user.id
                )
            )

            return self.account_response(
                (
                    "Identity verified successfully, but the "
                    "virtual account creation outcome could not "
                    "be confirmed. Contact support for account "
                    "reconciliation. Do not submit KYC again."
                ),
                "verified",
                account
            )

        return self.account_response(
            (
                "Identity verified successfully. "
                "Your permanent virtual account has been generated."
            ),
            "verified",
            dedicated_account
        )

    async def provision_existing_verified_user(
        self,
        user: User,
        payload: DedicatedAccountProvisionRequest
    ) -> dict:

        locked_user = self.db.scalar(
            select(User)
            .where(User.id == user.id)
            .with_for_update()
        )

        if locked_user is None:
            self.db.rollback()
            raise KYCServiceError("User not found.")

        if not locked_user.is_email_verified:
            self.db.rollback()
            raise KYCServiceError(
                "Verify your email address before provisioning an account."
            )

        if locked_user.kyc_status != "verified":
            self.db.rollback()
            raise KYCServiceError(
                "Only KYC-verified customers can receive virtual accounts."
            )

        record = self.db.scalar(
            select(KYCRecord)
            .where(
                KYCRecord.user_id == locked_user.id,
                KYCRecord.status == "verified"
            )
            .with_for_update()
        )

        if record is None:
            self.db.rollback()
            raise KYCServiceError(
                "No verified identity record exists for this customer."
            )

        supplied_identity_hash = self.identity_fingerprint(
            payload.identity_number
        )

        if not hmac.compare_digest(
            supplied_identity_hash,
            record.identity_fingerprint
        ):
            self.db.rollback()
            raise KYCServiceError(
                "The submitted identity number does not match "
                "your verified identity."
            )

        if payload.identity_type != record.identity_type:
            self.db.rollback()
            raise KYCServiceError(
                "The submitted identity type does not match "
                "your verified identity."
            )

        supplied_person_hash = self.person_fingerprint(
            payload.first_name,
            payload.last_name,
            payload.date_of_birth
        )

        if not hmac.compare_digest(
            supplied_person_hash,
            record.person_fingerprint
        ):
            self.db.rollback()
            raise KYCServiceError(
                "The submitted personal details do not match "
                "your verified identity."
            )

        account = self.db.scalar(
            select(DedicatedAccount)
            .where(
                DedicatedAccount.user_id == locked_user.id
            )
            .with_for_update()
        )

        if account is not None:
            if account.status == "active":
                self.db.rollback()

                return self.account_response(
                    "Your permanent virtual account is already active.",
                    "verified",
                    account
                )

            if account.provider_reference:
                self.db.rollback()

                return await self.retry_dedicated_account(
                    user=locked_user
                )

            self.db.rollback()

            raise KYCServiceError(
                "An account provisioning attempt already exists, "
                "but its provider reference was not saved. "
                "Automatic creation is unsafe. Contact support "
                "for provider reconciliation."
            )

        locked_user.full_name = (
            f"{payload.first_name.strip()} "
            f"{payload.last_name.strip()}"
        )

        locked_user.phone_number = payload.phone_number

        account = DedicatedAccount(
            user_id=locked_user.id,
            provider="flutterwave",
            currency="NGN",
            status="pending"
        )

        try:
            self.db.add(account)
            self.db.commit()
            self.db.refresh(account)

        except IntegrityError as exc:
            self.db.rollback()

            raise KYCServiceError(
                "An account provisioning record already exists. "
                "Contact support if your account is not active."
            ) from exc

        try:
            flutterwave = FlutterwaveService()

            stable_reference = (
                f"paysplit_{account.id.hex}"
            )

            account_details = (
                await flutterwave.create_permanent_account(
                    email=locked_user.email,
                    first_name=payload.first_name,
                    last_name=payload.last_name,
                    phone_number=payload.phone_number,
                    identity_type=payload.identity_type,
                    identity_number=payload.identity_number,
                    tx_ref=stable_reference
                )
            )

            self.save_account_details(
                account,
                account_details
            )

            self.db.commit()
            self.db.refresh(account)

        except Exception as exc:
            self.db.rollback()

            logger.exception(
                "Existing verified user account provisioning "
                "requires reconciliation: %s",
                locked_user.id
            )

            raise FlutterwaveError(
                "Account creation could not be confirmed. "
                "Contact support for provider reconciliation. "
                "Do not submit another provisioning request."
            ) from exc

        return self.account_response(
            "Your permanent virtual account has been generated.",
            "verified",
            account
        )

    async def retry_dedicated_account(
        self,
        user: User
    ) -> dict:

        locked_user = self.db.scalar(
            select(User)
            .where(User.id == user.id)
            .with_for_update()
        )

        if locked_user is None:
            self.db.rollback()
            raise KYCServiceError("User not found.")

        if locked_user.kyc_status != "verified":
            self.db.rollback()
            raise KYCServiceError(
                "Complete identity verification before recovering "
                "your virtual account."
            )

        account = self.db.scalar(
            select(DedicatedAccount)
            .where(
                DedicatedAccount.user_id == locked_user.id
            )
            .with_for_update()
        )

        if account is None:
            self.db.rollback()
            raise KYCServiceError(
                "No virtual account record exists for this user."
            )

        if account.status == "active":
            self.db.rollback()

            return self.account_response(
                "Your permanent virtual account is already active.",
                "verified",
                account
            )

        if not account.provider_reference:
            self.db.rollback()

            raise KYCServiceError(
                "The original account creation has no saved "
                "Flutterwave reference. Automatic retry is unsafe. "
                "Contact support for provider reconciliation."
            )

        if account.provider != "flutterwave":
            self.db.rollback()
            raise KYCServiceError(
                "This account uses an unsupported provider."
            )

        try:
            flutterwave = FlutterwaveService()

            account_details = (
                await flutterwave.get_virtual_account(
                    order_ref=account.provider_reference
                )
            )

            self.save_account_details(
                account,
                account_details
            )

            self.db.commit()
            self.db.refresh(account)

        except (FlutterwaveError, IntegrityError) as exc:
            self.db.rollback()

            logger.exception(
                "Virtual account recovery failed for user %s",
                locked_user.id
            )

            raise FlutterwaveError(
                "The existing virtual account could not be recovered."
            ) from exc

        return self.account_response(
            "Your existing permanent virtual account has been recovered.",
            "verified",
            account
        )

    def get_dedicated_account(
        self,
        user: User
    ) -> dict:

        current_user = self.db.scalar(
            select(User)
            .where(User.id == user.id)
        )

        if current_user is None:
            raise KYCServiceError("User not found.")

        if current_user.kyc_status != "verified":
            raise KYCServiceError(
                "Complete identity verification before accessing "
                "your virtual account."
            )

        account = self.db.scalar(
            select(DedicatedAccount)
            .where(
                DedicatedAccount.user_id == current_user.id
            )
        )

        if account is None:
            raise KYCServiceError(
                "Your virtual account has not been generated yet."
            )

        if account.status != "active":
            raise KYCServiceError(
                "Your virtual account is not active yet."
            )

        return self.account_response(
            "Your permanent virtual account details.",
            "verified",
            account
        )
