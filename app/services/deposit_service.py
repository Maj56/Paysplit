
import logging
import uuid

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.deposit import Deposit
from app.models.dedicated_account import DedicatedAccount
from app.models.wallet import Wallet
from app.models.ledger_account import LedgerAccount
from app.models.pay_schedule import PaySchedule
from app.models.scheduled_deposit import ScheduledDeposit


from app.services.flutterwave_service import (
    FlutterwaveService,
    FlutterwaveError
)

from app.services.ledger_service import (
    LedgerService,
    LedgerServiceError
)

from app.services.split_service import SplitService


logger = logging.getLogger(__name__)


class DepositServiceError(Exception):
    pass


class DepositService:

    CLEARING_ACCOUNT_NAME = "Flutterwave Collection Clearing"

    TEMPORARY_REFERENCE_PREFIX = "paysplit_tmp_"
    PERMANENT_REFERENCE_PREFIX = "paysplit_"

    @staticmethod
    def to_kobo(amount: Decimal) -> int:

        value = amount * Decimal("100")

        if value != value.to_integral_value():
            raise DepositServiceError(
                "Deposit amount has invalid kobo precision."
            )

        result = int(value)

        if result <= 0:
            raise DepositServiceError(
                "Deposit amount must be positive."
            )

        return result

    @staticmethod
    def get_account_id(tx_ref: str) -> uuid.UUID:

        prefix = DepositService.PERMANENT_REFERENCE_PREFIX

        if (
            not isinstance(tx_ref, str)
            or not tx_ref.startswith(prefix)
        ):
            raise DepositServiceError(
                "Invalid PaySplit transaction reference."
            )

        identifier = tx_ref[len(prefix):]

        if (
            len(identifier) != 32
            or any(
                character not in "0123456789abcdef"
                for character in identifier
            )
        ):
            raise DepositServiceError(
                "Invalid PaySplit account reference."
            )

        try:
            return uuid.UUID(hex=identifier)

        except ValueError as exc:
            raise DepositServiceError(
                "Invalid PaySplit account reference."
            ) from exc

    @staticmethod
    def identify_payment_type(tx_ref: str) -> bool:
        """
        Returns True for temporary deposits.
        Returns False for permanent virtual-account deposits.
        Rejects unknown or malformed references.
        """

        if not isinstance(tx_ref, str):
            raise DepositServiceError(
                "Invalid PaySplit transaction reference."
            )

        temporary_prefix = (
            DepositService.TEMPORARY_REFERENCE_PREFIX
        )

        permanent_prefix = (
            DepositService.PERMANENT_REFERENCE_PREFIX
        )

        if tx_ref.startswith(temporary_prefix):

            identifier = tx_ref[len(temporary_prefix):]

            if (
                len(identifier) != 32
                or any(
                    character not in "0123456789abcdef"
                    for character in identifier
                )
            ):
                raise DepositServiceError(
                    "Invalid temporary deposit reference."
                )

            return True

        if tx_ref.startswith(permanent_prefix):

            # This also validates the permanent UUID reference.
            DepositService.get_account_id(tx_ref)

            return False

        raise DepositServiceError(
            "Unrecognized PaySplit payment reference."
        )

    @staticmethod
    def get_or_create_clearing_account(
        db: Session
    ) -> LedgerAccount:

        db.execute(
            text("SELECT pg_advisory_xact_lock(781245903)")
        )

        account = db.scalar(
            select(LedgerAccount)
            .where(
                LedgerAccount.name ==
                DepositService.CLEARING_ACCOUNT_NAME,
                LedgerAccount.user_id.is_(None),
                LedgerAccount.wallet_id.is_(None),
                LedgerAccount.currency == "NGN"
            )
            .with_for_update()
        )

        if account is not None:

            if (
                account.account_type != "asset"
                or account.normal_balance != "debit"
            ):
                raise DepositServiceError(
                    "The collection clearing account is misconfigured."
                )

            return account

        account = LedgerAccount(
            user_id=None,
            wallet_id=None,
            name=DepositService.CLEARING_ACCOUNT_NAME,
            account_type="asset",
            normal_balance="debit",
            balance_kobo=0,
            currency="NGN"
        )

        db.add(account)
        db.flush()

        return account

    @staticmethod
    def get_or_create_wallet_ledger(
        db: Session,
        wallet: Wallet
    ) -> LedgerAccount:

        account = db.scalar(
            select(LedgerAccount)
            .where(
                LedgerAccount.wallet_id == wallet.id
            )
            .with_for_update()
        )

        if account is not None:

            if account.currency != wallet.currency:
                raise DepositServiceError(
                    "Wallet ledger currency does not match the wallet."
                )

            return account

        account = LedgerAccount(
            user_id=wallet.user_id,
            wallet_id=wallet.id,
            name=f"{wallet.name} Ledger",
            account_type="wallet",
            normal_balance="credit",
            balance_kobo=0,
            currency=wallet.currency
        )

        db.add(account)
        db.flush()

        return account

    async def create_temporary_deposit(
        self,
        db: Session,
        user_id: uuid.UUID,
        amount: Decimal,
        email: str,
        fullname: str | None = None,
        phone_number: str | None = None
    ) -> dict:

        try:
            amount = Decimal(str(amount))

        except (InvalidOperation, TypeError, ValueError) as exc:
            raise DepositServiceError(
                "Invalid deposit amount."
            ) from exc

        if not amount.is_finite() or amount <= 0:
            raise DepositServiceError(
                "Deposit amount must be greater than zero."
            )

        if amount != amount.to_integral_value():
            raise DepositServiceError(
                "Bank transfer deposits must use whole-naira amounts."
            )

        if not email:
            raise DepositServiceError(
                "Customer email is required."
            )

        # Check that the user can receive the deposit
        # before requesting a temporary bank account.
        wallet = db.scalar(
            select(Wallet).where(
                Wallet.user_id == user_id,
                Wallet.is_main.is_(True),
                Wallet.currency == "NGN"
            )
        )

        if wallet is None:
            raise DepositServiceError(
                "You must have a main NGN wallet before depositing."
            )

        payment_reference = (
            f"{self.TEMPORARY_REFERENCE_PREFIX}"
            f"{uuid.uuid4().hex}"
        )

        deposit = Deposit(
            user_id=user_id,
            dedicated_account_id=None,
            provider="flutterwave",
            provider_transaction_id=None,
            provider_reference=None,
            payment_reference=payment_reference,
            amount=amount,
            currency="NGN",
            status="pending"
        )

        try:
            db.add(deposit)
            db.commit()

        except IntegrityError as exc:
            db.rollback()

            raise DepositServiceError(
                "Unable to create the temporary deposit."
            ) from exc

        try:

            flutterwave = FlutterwaveService()

            result = await flutterwave.create_bank_transfer_charge(
                amount=int(amount),
                email=email,
                tx_ref=payment_reference,
                fullname=fullname,
                phone_number=phone_number
            )

            authorization = result["meta"]["authorization"]

            return {
                "status": "pending",
                "payment_reference": payment_reference,
                "amount": str(amount),
                "currency": "NGN",
                "account_number": authorization["transfer_account"],
                "bank_name": authorization["transfer_bank"],
                "message": (
                    "Transfer to the account provided to complete your deposit."
                )
            }

        except FlutterwaveError:
            logger.exception(
                "Flutterwave temporary deposit request failed for user %s.",
                user_id
            )
            raise

        except Exception:
            logger.exception(
                "Unexpected temporary deposit error for user %s.",
                user_id
            )
            raise

    async def process_payment(
        self,
        db: Session,
        transaction_id: int,
        webhook_tx_ref: str
    ) -> dict:

        if not webhook_tx_ref:
            raise DepositServiceError(
                "Transaction reference is missing."
            )

        # Determine payment type before processing.
        is_temporary = self.identify_payment_type(
            webhook_tx_ref
        )

        flutterwave = FlutterwaveService()

        # Always verify the transaction directly with Flutterwave.
        verified = await flutterwave.verify_transaction(
            transaction_id
        )

        if verified.get("status") != "successful":
            raise DepositServiceError(
                "Flutterwave has not confirmed a successful payment."
            )

        if verified.get("tx_ref") != webhook_tx_ref:
            raise DepositServiceError(
                "Verified transaction reference does not match."
            )

        if verified.get("currency") != "NGN":
            raise DepositServiceError(
                "Only NGN deposits are supported."
            )

        if verified.get("payment_type") != "bank_transfer":
            raise DepositServiceError(
                "This payment method is not supported for deposits."
            )

        try:
            amount = Decimal(
                str(verified.get("amount"))
            )

        except (InvalidOperation, TypeError, ValueError) as exc:
            raise DepositServiceError(
                "Flutterwave returned an invalid deposit amount."
            ) from exc

        if not amount.is_finite() or amount <= 0:
            raise DepositServiceError(
                "Invalid deposit amount."
            )

        amount_kobo = self.to_kobo(amount)

        provider_reference = verified.get("flw_ref")

        if not provider_reference:
            raise DepositServiceError(
                "Flutterwave transaction reference is missing."
            )

        provider_reference = str(provider_reference)
        transaction_id_str = str(transaction_id)

        try:

            # --------------------------------------------------
            # TEMPORARY BANK TRANSFER
            # --------------------------------------------------

            if is_temporary:

                deposit = db.scalar(
                    select(Deposit)
                    .where(
                        Deposit.payment_reference == webhook_tx_ref,
                        Deposit.provider == "flutterwave"
                    )
                    .with_for_update()
                )

                if deposit is None:
                    raise DepositServiceError(
                        "No pending deposit matches this payment reference."
                    )

                if deposit.status != "pending":
                    db.rollback()

                    return {
                        "status": "duplicate",
                        "message": (
                            "This temporary deposit has already been processed."
                        )
                    }

                if deposit.currency != "NGN":
                    raise DepositServiceError(
                        "The pending deposit currency is unsupported."
                    )

                if deposit.amount != amount:
                    raise DepositServiceError(
                        "The received amount does not match the requested deposit."
                    )

                if deposit.dedicated_account_id is not None:
                    raise DepositServiceError(
                        "Temporary deposit has an unexpected dedicated account."
                    )

            # --------------------------------------------------
            # PERMANENT VIRTUAL ACCOUNT
            # --------------------------------------------------

            else:

                account_id = self.get_account_id(
                    webhook_tx_ref
                )

                account = db.scalar(
                    select(DedicatedAccount)
                    .where(
                        DedicatedAccount.id == account_id,
                        DedicatedAccount.provider == "flutterwave",
                        DedicatedAccount.status == "active"
                    )
                    .with_for_update()
                )

                if account is None:
                    raise DepositServiceError(
                        "No active PaySplit account matches this payment."
                    )

                if account.currency != "NGN":
                    raise DepositServiceError(
                        "The receiving account currency is unsupported."
                    )

                deposit = None

            # --------------------------------------------------
            # DUPLICATE TRANSACTION PROTECTION
            # --------------------------------------------------

            existing = db.scalar(
                select(Deposit).where(
                    Deposit.provider == "flutterwave",
                    Deposit.provider_transaction_id ==
                    transaction_id_str
                )
            )

            if existing is not None:
                db.rollback()

                return {
                    "status": "duplicate",
                    "message": (
                        "This deposit transaction has already been processed."
                    )
                }

            existing_reference = db.scalar(
                select(Deposit).where(
                    Deposit.provider == "flutterwave",
                    Deposit.provider_reference ==
                    provider_reference
                )
            )

            if existing_reference is not None:
                db.rollback()

                return {
                    "status": "duplicate",
                    "message": (
                        "This provider reference has already been processed."
                    )
                }

            # --------------------------------------------------
            # IDENTIFY THE DEPOSIT OWNER
            # --------------------------------------------------

            if is_temporary:
                user_id = deposit.user_id

            else:
                user_id = account.user_id

            # Always use the user's designated main NGN wallet.
            wallet = db.scalar(
                select(Wallet)
                .where(
                    Wallet.user_id == user_id,
                    Wallet.is_main.is_(True),
                    Wallet.currency == "NGN"
                )
                .with_for_update()
            )

            if wallet is None:
                raise DepositServiceError(
                    "The user does not have a main NGN wallet."
                )

            clearing_account = self.get_or_create_clearing_account(
                db
            )

            wallet_ledger = self.get_or_create_wallet_ledger(
                db,
                wallet
            )

            if wallet_ledger.currency != "NGN":
                raise DepositServiceError(
                    "Wallet ledger currency does not match the deposit."
                )

            # --------------------------------------------------
            # CREATE OR COMPLETE THE DEPOSIT
            # --------------------------------------------------

            if is_temporary:

                deposit.provider_transaction_id = transaction_id_str
                deposit.provider_reference = provider_reference
                deposit.verified_at = datetime.now(timezone.utc)
                deposit.status = "successful"

            else:

                deposit = Deposit(
                    user_id=user_id,
                    dedicated_account_id=account.id,
                    provider="flutterwave",
                    provider_transaction_id=transaction_id_str,
                    provider_reference=provider_reference,
                    payment_reference=None,
                    amount=amount,
                    currency="NGN",
                    status="successful",
                    verified_at=datetime.now(timezone.utc)
                )

                db.add(deposit)

            db.flush()

            deposit_id = deposit.id

            # --------------------------------------------------
            # DOUBLE-ENTRY LEDGER POSTING
            # --------------------------------------------------

            LedgerService.post_journal(
                db=db,
                reference=f"deposit_{deposit_id.hex}",
                description="Verified Flutterwave wallet deposit",
                entries=[
                    {
                        "ledger_account_id": clearing_account.id,
                        "entry_type": "debit",
                        "amount_kobo": amount_kobo
                    },
                    {
                        "ledger_account_id": wallet_ledger.id,
                        "entry_type": "credit",
                        "amount_kobo": amount_kobo
                    }
                ]
            )

            wallet.balance = (
                Decimal(str(wallet.balance)) + amount
            )

            # Commit the deposit and wallet credit before splitting.
            db.commit()

        except (DepositServiceError, LedgerServiceError):
            db.rollback()
            raise

        except IntegrityError:
            db.rollback()

            # A concurrent webhook may have committed the same
            # transaction while this request was processing.
            existing = db.scalar(
                select(Deposit).where(
                    Deposit.provider == "flutterwave",
                    Deposit.provider_transaction_id ==
                    transaction_id_str
                )
            )

            if existing is not None:
                return {
                    "status": "duplicate",
                    "message": (
                        "This deposit transaction has already been processed."
                    )
                }

            raise DepositServiceError(
                "Deposit could not be recorded because of a database conflict."
            )

        except Exception:
            db.rollback()

            logger.exception(
                "Deposit processing failed for transaction %s",
                transaction_id
            )

            raise


        # ------------------------------------------------------
        # DEPOSIT SPLITTING MODE
        # ------------------------------------------------------

        # The deposit and wallet credit have already been committed.
        # Nothing in this section should reverse that credit.

        try:
            schedule = db.scalar(
                select(PaySchedule)
                .where(PaySchedule.user_id == user_id)
                .with_for_update()
            )

            # Preserve existing behaviour for users without
            # a schedule or users who selected immediate mode.
            if schedule is None or schedule.mode == "immediate":

                split_result = await SplitService().execute_split(
                    db=db,
                    user_id=user_id,
                    source_reference=f"deposit_{deposit_id.hex}",
                    total_amount=amount
                )

            elif schedule.mode == "manual":

                split_result = {
                    "status": "manual",
                    "message": (
                        "Deposit credited. Automatic splitting "
                        "is disabled for manual mode."
                    )
                }

            elif schedule.mode == "scheduled":

                if (
                    not schedule.is_active
                    or schedule.next_execution_at is None
                ):
                    raise DepositServiceError(
                        "Scheduled splitting is not ready. "
                        "Please update the pay schedule."
                    )

                # Each verified deposit gets its own queue record.
                # Existing deposits are never merged together.
                queued_deposit = db.scalar(
                    select(ScheduledDeposit).where(
                        ScheduledDeposit.deposit_id == deposit_id
                    )
                )

                if queued_deposit is None:

                    queued_deposit = ScheduledDeposit(
                        user_id=user_id,
                        schedule_id=schedule.id,
                        deposit_id=deposit_id,
                        amount=amount,
                        currency="NGN",
                        status="pending",
                        scheduled_for=schedule.next_execution_at,
                    )

                    db.add(queued_deposit)

                    try:
                        db.commit()
                        db.refresh(queued_deposit)

                    except IntegrityError:
                        db.rollback()

                        # A concurrent request may have queued
                        # this same deposit already.
                        queued_deposit = db.scalar(
                            select(ScheduledDeposit).where(
                                ScheduledDeposit.deposit_id == deposit_id
                            )
                        )

                        if queued_deposit is None:
                            raise

                split_result = {
                    "status": "scheduled",
                    "message": (
                        "Deposit credited and queued for scheduled splitting."
                    ),
                    "scheduled_deposit_id": str(queued_deposit.id),
                    "scheduled_for": (
                        queued_deposit.scheduled_for.isoformat()
                    ),
                    "queue_status": queued_deposit.status,
                }

            else:
                raise DepositServiceError(
                    "Unsupported pay schedule mode."
                )

        except Exception:

            db.rollback()

            logger.exception(
                "Deposit %s was credited, but its splitting "
                "operation requires attention.",
                deposit_id
            )

            split_result = {
                "status": "retry_required",
                "message": (
                    "Deposit credited. Split processing requires attention."
                )
            }

        return {
            "status": "successful",
            "message": "Deposit verified and wallet credited.",
            "deposit_id": str(deposit_id),
            "amount": str(amount),
            "currency": "NGN",
            "split": split_result
        }

