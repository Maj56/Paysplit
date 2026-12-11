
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

        prefix = "paysplit_"

        if not isinstance(tx_ref, str) or not tx_ref.startswith(prefix):
            raise DepositServiceError(
                "Invalid PaySplit transaction reference."
            )

        identifier = tx_ref[len(prefix):]

        if len(identifier) != 32:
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
            .where(LedgerAccount.wallet_id == wallet.id)
            .with_for_update()
        )

        if account is not None:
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

        flutterwave = FlutterwaveService()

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
            amount = Decimal(str(verified.get("amount")))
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

        account_id = self.get_account_id(webhook_tx_ref)

        try:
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

            existing = db.scalar(
                select(Deposit).where(
                    Deposit.provider_transaction_id ==
                    str(transaction_id)
                )
            )

            if existing is not None:
                db.rollback()

                return {
                    "status": "duplicate",
                    "message": "This deposit has already been processed."
                }

            existing_reference = db.scalar(
                select(Deposit).where(
                    Deposit.provider_reference ==
                    str(provider_reference)
                )
            )

            if existing_reference is not None:
                db.rollback()

                return {
                    "status": "duplicate",
                    "message": "This provider reference has already been processed."
                }

            # Always select the user's designated main NGN wallet.
            wallet = db.scalar(
                select(Wallet)
                .where(
                    Wallet.user_id == account.user_id,
                    Wallet.is_main.is_(True),
                    Wallet.currency == "NGN"
                )
                .with_for_update()
            )

            if wallet is None:
                raise DepositServiceError(
                    "The user does not have a main NGN wallet."
                )

            clearing_account = self.get_or_create_clearing_account(db)

            wallet_ledger = self.get_or_create_wallet_ledger(
                db,
                wallet
            )

            if wallet_ledger.currency != "NGN":
                raise DepositServiceError(
                    "Wallet ledger currency does not match the deposit."
                )

            deposit = Deposit(
                user_id=account.user_id,
                dedicated_account_id=account.id,
                provider="flutterwave",
                provider_transaction_id=str(transaction_id),
                provider_reference=str(provider_reference),
                amount=amount,
                currency="NGN",
                status="successful",
                verified_at=datetime.now(timezone.utc)
            )

            db.add(deposit)
            db.flush()

            deposit_id = deposit.id
            user_id = account.user_id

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

            existing = db.scalar(
                select(Deposit).where(
                    Deposit.provider_transaction_id ==
                    str(transaction_id)
                )
            )

            if existing is not None:
                return {
                    "status": "duplicate",
                    "message": "This deposit has already been processed."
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

        # The deposit is already committed.
        # A split failure must never reverse the deposit.
        try:
            split_result = await SplitService().execute_split(
                db=db,
                user_id=user_id,
                source_reference=f"deposit_{deposit_id.hex}",
                total_amount=amount
            )

        except Exception:
            db.rollback()

            logger.exception(
                "Deposit %s was credited, but automatic split execution failed.",
                deposit_id
            )

            split_result = {
                "status": "retry_required",
                "message": (
                    "Deposit credited. Split execution requires reconciliation."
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
