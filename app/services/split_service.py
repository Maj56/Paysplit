
import logging
import uuid

from decimal import Decimal, ROUND_DOWN

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.split_run import SplitRun
from app.models.transaction import Transaction
from app.models.split_rules import SplitRule
from app.models.beneficiary import Beneficiary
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


logger = logging.getLogger(__name__)


class SplitServiceError(Exception):
    pass


class SplitService:

    @staticmethod
    def whole_naira(amount: Decimal) -> Decimal:
        return amount.quantize(
            Decimal("1"),
            rounding=ROUND_DOWN
        )

    async def execute_split(
        self,
        db: Session,
        user_id: uuid.UUID,
        source_reference: str,
        total_amount: Decimal
    ) -> dict:

        try:
            total_amount = Decimal(str(total_amount))

            if not total_amount.is_finite() or total_amount <= 0:
                raise SplitServiceError(
                    "Invalid split amount."
                )

            if not source_reference:
                raise SplitServiceError(
                    "A source reference is required."
                )

            existing_run = db.scalar(
                select(SplitRun)
                .where(
                    SplitRun.user_id == user_id,
                    SplitRun.source_reference == source_reference
                )
                .with_for_update()
            )

            if existing_run is not None:
                return {
                    "status": existing_run.status,
                    "message": "This split run already exists.",
                    "split_run_id": str(existing_run.id)
                }

            # Always use the designated main NGN wallet.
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
                raise SplitServiceError(
                    "User main NGN wallet was not found."
                )

            rules = db.scalars(
                select(SplitRule)
                .where(
                    SplitRule.user_id == user_id,
                    SplitRule.is_active.is_(True)
                )
                .order_by(
                    SplitRule.priority.asc(),
                    SplitRule.created_at.asc()
                )
            ).all()

            split_run = SplitRun(
                user_id=user_id,
                source_reference=source_reference,
                total_amount=total_amount,
                currency="NGN",
                status="pending"
            )

            db.add(split_run)
            db.flush()

            if not rules:
                split_run.status = "completed"
                db.commit()

                return {
                    "status": "completed",
                    "message": "No active split rules. Funds remain in the main wallet.",
                    "split_run_id": str(split_run.id)
                }

            allocations = []
            allocated_total = Decimal("0.00")

            for rule in rules:

                if rule.allocation_type == "percentage":
                    allocation = (
                        total_amount *
                        Decimal(str(rule.amount)) /
                        Decimal("100")
                    )

                elif rule.allocation_type == "fixed":
                    allocation = Decimal(str(rule.amount))

                else:
                    raise SplitServiceError(
                        "Unsupported allocation type."
                    )

                allocation = self.whole_naira(allocation)

                if allocation <= 0:
                    continue

                allocated_total += allocation

                if allocated_total > total_amount:
                    raise SplitServiceError(
                        "Split rules allocate more than the deposited amount."
                    )

                if rule.wallet_id is not None:

                    if rule.wallet_id != wallet.id:
                        raise SplitServiceError(
                            "A split rule references an unsupported wallet."
                        )

                    # This allocation stays in the main wallet.
                    continue

                if rule.beneficiary_id is None:
                    raise SplitServiceError(
                        "A split rule has no valid destination."
                    )

                beneficiary = db.scalar(
                    select(Beneficiary).where(
                        Beneficiary.id == rule.beneficiary_id,
                        Beneficiary.user_id == user_id
                    )
                )

                if beneficiary is None:
                    raise SplitServiceError(
                        "A split rule references an invalid beneficiary."
                    )

                allocations.append({
                    "rule": rule,
                    "beneficiary": beneficiary,
                    "amount": allocation
                })

            split_run.status = "processing"
            db.commit()

        except Exception:
            db.rollback()
            raise

        flutterwave = FlutterwaveService()

        successful_count = 0
        pending_count = 0
        failed_count = 0

        for allocation in allocations:

            rule = allocation["rule"]
            beneficiary = allocation["beneficiary"]
            amount = allocation["amount"]

            idempotency_key = (
                f"split_{split_run.id.hex}_{rule.id.hex}"
            )

            try:
                existing_transaction = db.scalar(
                    select(Transaction).where(
                        Transaction.idempotency_key == idempotency_key
                    )
                )

                if existing_transaction is not None:
                    if existing_transaction.status == "successful":
                        successful_count += 1
                    elif existing_transaction.status == "failed":
                        failed_count += 1
                    else:
                        pending_count += 1

                    continue

                transaction = Transaction(
                    split_run_id=split_run.id,
                    idempotency_key=idempotency_key,
                    transaction_type="bank_transfer",
                    destination_reference=beneficiary.account_number,
                    amount=amount,
                    currency="NGN",
                    status="pending"
                )

                db.add(transaction)
                db.commit()
                db.refresh(transaction)

                transfer = await flutterwave.initiate_bank_transfer(
                    bank_code=beneficiary.bank_code,
                    account_number=beneficiary.account_number,
                    amount=amount,
                    reference=idempotency_key,
                    beneficiary_name=beneficiary.account_name,
                    narration=f"PaySplit: {rule.name}"
                )

                transfer_id = int(transfer["id"])

                transaction.provider_reference = str(transfer_id)
                db.commit()

                verified_transfer = await flutterwave.get_transfer(
                    transfer_id
                )

                transfer_status = str(
                    verified_transfer.get("status", "")
                ).upper()

                if transfer_status in (
                    "SUCCESSFUL",
                    "SUCCESS",
                    "COMPLETED"
                ):

                    wallet = db.scalar(
                        select(Wallet)
                        .where(
                            Wallet.id == wallet.id,
                            Wallet.user_id == user_id,
                            Wallet.is_main.is_(True)
                        )
                        .with_for_update()
                    )

                    if wallet is None:
                        raise SplitServiceError(
                            "Main wallet was not found."
                        )

                    wallet_ledger = db.scalar(
                        select(LedgerAccount)
                        .where(
                            LedgerAccount.wallet_id == wallet.id
                        )
                        .with_for_update()
                    )

                    if wallet_ledger is None:
                        raise SplitServiceError(
                            "Wallet ledger account was not found."
                        )

                    clearing_account = db.scalar(
                        select(LedgerAccount)
                        .where(
                            LedgerAccount.name ==
                            "Flutterwave Collection Clearing",
                            LedgerAccount.user_id.is_(None),
                            LedgerAccount.wallet_id.is_(None),
                            LedgerAccount.currency == "NGN"
                        )
                        .with_for_update()
                    )

                    if clearing_account is None:
                        raise SplitServiceError(
                            "Collection clearing account was not found."
                        )

                    amount_kobo = int(amount * Decimal("100"))

                    if Decimal(str(wallet.balance)) < amount:
                        raise SplitServiceError(
                            "Insufficient wallet balance for payout."
                        )

                    LedgerService.post_journal(
                        db=db,
                        reference=f"payout_{transaction.id.hex}",
                        description="PaySplit beneficiary bank transfer",
                        split_run_id=split_run.id,
                        entries=[
                            {
                                "ledger_account_id": wallet_ledger.id,
                                "entry_type": "debit",
                                "amount_kobo": amount_kobo
                            },
                            {
                                "ledger_account_id": clearing_account.id,
                                "entry_type": "credit",
                                "amount_kobo": amount_kobo
                            }
                        ]
                    )

                    wallet.balance = (
                        Decimal(str(wallet.balance)) - amount
                    )

                    transaction.status = "successful"
                    db.commit()

                    successful_count += 1

                elif transfer_status in ("FAILED", "FAILURE"):

                    transaction.status = "failed"
                    db.commit()
                    failed_count += 1

                else:
                    # Never assume an unsettled transfer succeeded.
                    pending_count += 1

            except FlutterwaveError:
                db.rollback()

                logger.exception(
                    "Flutterwave payout requires reconciliation: %s",
                    idempotency_key
                )

                pending_count += 1

            except Exception:
                db.rollback()

                logger.exception(
                    "Split allocation failed: %s",
                    idempotency_key
                )

                pending_count += 1

        try:
            if pending_count:
                split_run.status = "processing"
            elif failed_count:
                split_run.status = "failed"
            else:
                split_run.status = "completed"

            db.commit()

        except Exception:
            db.rollback()
            raise

        return {
            "status": split_run.status,
            "split_run_id": str(split_run.id),
            "successful_transfers": successful_count,
            "pending_transfers": pending_count,
            "failed_transfers": failed_count
        }
