
import logging
import uuid
import calendar

from decimal import Decimal, ROUND_DOWN
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, or_
from sqlalchemy.orm import Session

from app.models.split_run import SplitRun
from app.models.transaction import Transaction
from app.models.split_rules import SplitRule
from app.models.beneficiary import Beneficiary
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


logger = logging.getLogger(__name__)

SCHEDULED_DEPOSIT_LEASE = timedelta(minutes=10)
SCHEDULED_DEPOSIT_BATCH_SIZE = 50


class SplitServiceError(Exception):
    pass


class SplitService:

    @staticmethod
    def whole_naira(amount: Decimal) -> Decimal:
        return amount.quantize(
            Decimal("1"),
            rounding=ROUND_DOWN
        )

    @staticmethod
    def _get_transfer_status(transfer: dict) -> str:
        if not isinstance(transfer, dict):
            return ""

        data = transfer.get("data")

        if isinstance(data, dict):
            transfer = data

        return str(
            transfer.get("status", "")
        ).upper()

    async def _find_transfer(
        self,
        flutterwave: FlutterwaveService,
        transaction: Transaction
    ):
        transfer = await flutterwave.get_transfer_by_reference(
            flutterwave.build_transfer_reference(
                transaction.idempotency_key
            )
        )

        if transfer is not None:
            return transfer

        if transaction.provider_reference:
            try:
                transfer_id = int(transaction.provider_reference)

                return await flutterwave.get_transfer(
                    transfer_id
                )

            except (ValueError, TypeError):
                pass

        return None

    def _release_reservation(
        self,
        db: Session,
        transaction_id: uuid.UUID
    ):
        transaction = db.scalar(
            select(Transaction)
            .where(Transaction.id == transaction_id)
            .with_for_update()
        )

        if transaction is None:
            raise SplitServiceError(
                "Transaction not found during reservation release."
            )

        if transaction.reservation_status == "released":
            return

        if transaction.reservation_status == "settled":
            return

        if transaction.reservation_status != "reserved":
            return

        wallet = db.scalar(
            select(Wallet)
            .where(Wallet.id == transaction.wallet_id)
            .with_for_update()
        )

        if wallet is None:
            raise SplitServiceError(
                "Reserved wallet could not be found."
            )

        amount = Decimal(str(transaction.amount))
        reserved = Decimal(str(wallet.reserved_balance))

        if reserved < amount:
            raise SplitServiceError(
                "Wallet reservation balance is inconsistent."
            )

        wallet.reserved_balance = reserved - amount

        transaction.status = "failed"
        transaction.reservation_status = "released"

        db.commit()

    def _settle_reservation(
        self,
        db: Session,
        transaction_id: uuid.UUID
    ):
        transaction = db.scalar(
            select(Transaction)
            .where(Transaction.id == transaction_id)
            .with_for_update()
        )

        if transaction is None:
            raise SplitServiceError(
                "Transaction not found during settlement."
            )

        if transaction.reservation_status == "settled":
            return

        if transaction.reservation_status != "reserved":
            raise SplitServiceError(
                "Transaction has no active wallet reservation."
            )

        wallet = db.scalar(
            select(Wallet)
            .where(
                Wallet.id == transaction.wallet_id,
                Wallet.user_id.is_not(None)
            )
            .with_for_update()
        )

        if wallet is None:
            raise SplitServiceError(
                "Reserved wallet could not be found."
            )

        amount = Decimal(str(transaction.amount))
        balance = Decimal(str(wallet.balance))
        reserved = Decimal(str(wallet.reserved_balance))

        if balance < amount:
            raise SplitServiceError(
                "Wallet balance is insufficient for settlement."
            )

        if reserved < amount:
            raise SplitServiceError(
                "Wallet reservation balance is inconsistent."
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

        if amount_kobo <= 0:
            raise SplitServiceError(
                "Invalid payout amount."
            )

        LedgerService.post_journal(
            db=db,
            reference=f"payout_{transaction.id.hex}",
            description="PaySplit beneficiary bank transfer",
            split_run_id=transaction.split_run_id,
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

        wallet.balance = balance - amount
        wallet.reserved_balance = reserved - amount

        transaction.status = "successful"
        transaction.reservation_status = "settled"

        db.commit()


    async def _reconcile_transaction(
        self,
        db: Session,
        flutterwave: FlutterwaveService,
        transaction_id: uuid.UUID,
        submit_new_transfer: bool,
        beneficiary: Beneficiary | None = None,
        rule_name: str | None = None
    ):

        # Lock the payout so concurrent executions cannot submit it twice.
        transaction = db.scalar(
            select(Transaction)
            .where(Transaction.id == transaction_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )

        if transaction is None:
            raise SplitServiceError(
                "Transaction not found."
            )

        if transaction.reservation_status in ("settled", "released"):
            return

        if transaction.reservation_status != "reserved":
            return

        # Always look for an existing Flutterwave transfer first.
        transfer = await self._find_transfer(
            flutterwave,
            transaction
        )

        # Only a transaction that has never been submitted may initiate
        # a new transfer.
        if (
            transfer is None
            and submit_new_transfer
            and not transaction.transfer_submission_attempted
        ):

            if beneficiary is None:
                logger.warning(
                    "No beneficiary details available for transfer %s",
                    transaction.idempotency_key
                )
                return

            flutterwave_bank_code = beneficiary.flutterwave_bank_code

            if not flutterwave_bank_code:
                logger.error(
                    "Missing Flutterwave bank code for beneficiary %s. "
                    "Transfer not submitted: %s",
                    beneficiary.id,
                    transaction.idempotency_key
                )
                return

            # Persist the attempt BEFORE contacting Flutterwave.
            # A later execution must reconcile, not submit again.
            transaction.transfer_submission_attempted = True
            db.commit()

            try:
                response = await flutterwave.initiate_bank_transfer(
                    bank_code=flutterwave_bank_code,
                    account_number=beneficiary.account_number,
                    amount=Decimal(str(transaction.amount)),
                    reference=flutterwave.build_transfer_reference(
                        transaction.idempotency_key
                    ),
                    beneficiary_name=beneficiary.account_name,
                    narration=f"PaySplit: {rule_name or 'Split payout'}"
                )

                if isinstance(response, dict):
                    response_data = response.get("data")

                    if isinstance(response_data, dict):
                        response = response_data

                    transfer_id = response.get("id")

                    if transfer_id is not None:
                        transaction.provider_reference = str(transfer_id)
                        db.commit()

                # Confirm the transfer using its stable reference.
                transfer = await self._find_transfer(
                    flutterwave,
                    transaction
                )

            except FlutterwaveError:
                db.rollback()

                logger.exception(
                    "Flutterwave transfer outcome requires reconciliation: %s",
                    transaction.idempotency_key
                )

                # Do not reset the attempt flag.
                # Do not submit again when the outcome is uncertain.
                transfer = await self._find_transfer(
                    flutterwave,
                    transaction
                )

        elif transfer is None and transaction.transfer_submission_attempted:
            logger.warning(
                "Transfer submission was already attempted. "
                "Waiting for reconciliation; no duplicate submission: %s",
                transaction.idempotency_key
            )
            return

        if transfer is None:
            logger.warning(
                "Transfer is not yet available for reconciliation: %s",
                transaction.idempotency_key
            )
            return

        transfer_status = self._get_transfer_status(transfer)

        if transfer_status in (
            "SUCCESSFUL",
            "SUCCESS",
            "COMPLETED"
        ):
            self._settle_reservation(
                db,
                transaction_id
            )

        elif transfer_status in (
            "FAILED",
            "FAILURE"
        ):
            self._release_reservation(
                db,
                transaction_id
            )

        else:
            logger.info(
                "Transfer remains pending: %s (%s)",
                transaction.idempotency_key,
                transfer_status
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

            if (
                not total_amount.is_finite()
                or total_amount <= 0
            ):
                raise SplitServiceError(
                    "Invalid split amount."
                )

            if (
                not source_reference
                or len(source_reference) > 150
            ):
                raise SplitServiceError(
                    "A valid source reference is required."
                )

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

            existing_run = db.scalar(
                select(SplitRun)
                .where(
                    SplitRun.user_id == user_id,
                    SplitRun.source_reference == source_reference
                )
                .with_for_update()
            )

            new_transactions = {}

            if existing_run is None:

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
                        allocation = Decimal(
                            str(rule.amount)
                        )

                    else:
                        raise SplitServiceError(
                            "Unsupported allocation type."
                        )

                    allocation = self.whole_naira(
                        allocation
                    )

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

                        # This allocation remains in the main wallet.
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

                payout_total = sum(
                    (
                        item["amount"]
                        for item in allocations
                    ),
                    Decimal("0.00")
                )

                balance = Decimal(str(wallet.balance))
                reserved = Decimal(
                    str(wallet.reserved_balance)
                )

                available_balance = balance - reserved

                if payout_total > available_balance:
                    raise SplitServiceError(
                        "Insufficient available wallet balance after reservations."
                    )

                for allocation in allocations:

                    rule = allocation["rule"]
                    beneficiary = allocation["beneficiary"]
                    amount = allocation["amount"]

                    idempotency_key = (
                        f"split_{split_run.id.hex}_{rule.id.hex}"
                    )

                    transaction = Transaction(
                        split_run_id=split_run.id,
                        wallet_id=wallet.id,
                        idempotency_key=idempotency_key,
                        transaction_type="bank_transfer",
                        destination_reference=beneficiary.account_number,
                        amount=amount,
                        currency="NGN",
                        status="pending",
                        reservation_status="reserved"
                    )

                    db.add(transaction)

                    wallet.reserved_balance = (
                        Decimal(str(wallet.reserved_balance))
                        + amount
                    )

                    db.flush()

                    new_transactions[transaction.id] = {
                        "beneficiary": beneficiary,
                        "rule_name": rule.name
                    }

                if new_transactions:
                    split_run.status = "processing"
                else:
                    split_run.status = "completed"

                # Persist all reservations before external transfers.
                db.commit()

            else:
                split_run = existing_run

            transactions = db.scalars(
                select(Transaction)
                .where(
                    Transaction.split_run_id == split_run.id
                )
                .order_by(Transaction.created_at.asc())
            ).all()

        except SplitServiceError:
            db.rollback()
            raise

        except Exception:
            db.rollback()
            logger.exception("Unable to prepare split run.")
            raise SplitServiceError(
                "Unable to prepare split execution."
            )

        flutterwave = FlutterwaveService()

        for transaction in transactions:

            if transaction.reservation_status != "reserved":
                continue

            details = new_transactions.get(
                transaction.id
            )

            # Recover beneficiary details for transactions in an existing run.
            if details is None:
                matches = db.scalars(
                    select(Beneficiary).where(
                        Beneficiary.user_id == split_run.user_id,
                        Beneficiary.account_number
                        == transaction.destination_reference
                    )
                ).all()

                if (
                    len(matches) == 1
                    and matches[0].flutterwave_bank_code
                ):
                    details = {
                        "beneficiary": matches[0],
                        "rule_name": None
                    }
                else:
                    logger.warning(
                        "Skipping transfer %s: expected exactly one "
                        "beneficiary with a Flutterwave bank code; found %s",
                        transaction.id,
                        len(matches)
                    )

            try:
                await self._reconcile_transaction(
                    db=db,
                    flutterwave=flutterwave,
                    transaction_id=transaction.id,
                    submit_new_transfer=details is not None,
                    beneficiary=(
                        details["beneficiary"]
                        if details is not None
                        else None
                    ),
                    rule_name=(
                        details["rule_name"]
                        if details is not None
                        else None
                    )
                )

            except LedgerServiceError:
                db.rollback()

                logger.exception(
                    "Ledger settlement requires reconciliation: %s",
                    transaction.id
                )

            except Exception:
                db.rollback()

                logger.exception(
                    "Payout reconciliation failed: %s",
                    transaction.id
                )

        try:
            db.refresh(split_run)

            final_transactions = db.scalars(
                select(Transaction)
                .where(
                    Transaction.split_run_id == split_run.id
                )
            ).all()

            successful_count = sum(
                1 for item in final_transactions
                if item.status == "successful"
            )

            failed_count = sum(
                1 for item in final_transactions
                if item.status == "failed"
            )

            pending_count = sum(
                1 for item in final_transactions
                if item.status == "pending"
            )

            if pending_count:
                split_run.status = "processing"

            elif failed_count:
                split_run.status = "failed"

            else:
                split_run.status = "completed"

            db.commit()

            return {
                "status": split_run.status,
                "split_run_id": str(split_run.id),
                "successful_transfers": successful_count,
                "pending_transfers": pending_count,
                "failed_transfers": failed_count
            }

        except Exception:
            db.rollback()

            logger.exception(
                "Unable to finalize split run."
            )

            raise SplitServiceError(
                "Unable to finalize split execution."
            )

    async def reconcile_pending_transfers(
        self,
        db: Session,
        user_id: uuid.UUID,
        created_after=None
    ) -> dict:

        query = (
            select(Transaction.id)
            .join(
                SplitRun,
                Transaction.split_run_id == SplitRun.id
            )
            .where(
                SplitRun.user_id == user_id,
                Transaction.reservation_status == "reserved"
            )
        )

        # Protect historical pending transactions.
        if created_after is not None:
            query = query.where(
                Transaction.created_at >= created_after
            )

        transaction_ids = db.scalars(
            query
            .order_by(Transaction.created_at.asc())
            .limit(100)
        ).all()

        split_run_ids = (
            db.scalars(
                select(Transaction.split_run_id)
                .where(Transaction.id.in_(transaction_ids))
                .distinct()
            ).all()
            if transaction_ids else []
        )

        flutterwave = FlutterwaveService()

        checked = 0
        errors = 0

        for transaction_id in transaction_ids:
            try:
                await self._reconcile_transaction(
                    db=db,
                    flutterwave=flutterwave,
                    transaction_id=transaction_id,
                    submit_new_transfer=False
                )

                checked += 1

            except Exception:
                db.rollback()
                errors += 1

                logger.exception(
                    "Automatic payout reconciliation failed: %s",
                    transaction_id
                )

        db.expire_all()

        settled = 0
        released = 0
        pending = 0

        for transaction_id in transaction_ids:
            transaction = db.get(
                Transaction,
                transaction_id
            )

            if transaction is None:
                continue

            if transaction.reservation_status == "settled":
                settled += 1

            elif transaction.reservation_status == "released":
                released += 1

            elif transaction.reservation_status == "reserved":
                pending += 1

        # Keep the split-run status synchronized.
        for run_id in split_run_ids:
            split_run = db.get(SplitRun, run_id)

            if split_run is None:
                continue

            statuses = db.scalars(
                select(Transaction.status).where(
                    Transaction.split_run_id == run_id
                )
            ).all()

            if "pending" in statuses:
                split_run.status = "processing"

            elif "failed" in statuses:
                split_run.status = "failed"

            else:
                split_run.status = "completed"

        db.commit()

        return {
            "checked": checked,
            "settled": settled,
            "released": released,
            "pending": pending,
            "errors": errors
        }
    @staticmethod
    def _scheduled_utc_now():
        return datetime.now(timezone.utc)

    @staticmethod
    def _scheduled_as_utc(value):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    @staticmethod
    def _next_month(year, month):
        if month == 12:
            return year + 1, 1
        return year, month + 1

    @classmethod
    def _calculate_next_schedule_execution(cls, schedule, after):
        zone = ZoneInfo(schedule.timezone)
        local_after = cls._scheduled_as_utc(after).astimezone(zone)

        execution_time = schedule.execution_time
        if isinstance(execution_time, str):
            execution_time = time.fromisoformat(execution_time)

        if schedule.frequency == "daily":
            candidate_date = local_after.date()
            candidate = datetime.combine(
                candidate_date, execution_time, tzinfo=zone
            )

            if candidate <= local_after:
                candidate_date += timedelta(days=1)
                candidate = datetime.combine(
                    candidate_date, execution_time, tzinfo=zone
                )

        elif schedule.frequency == "weekly":
            days_ahead = (
                schedule.weekday - local_after.weekday()
            ) % 7

            candidate_date = local_after.date() + timedelta(
                days=days_ahead
            )

            candidate = datetime.combine(
                candidate_date, execution_time, tzinfo=zone
            )

            if candidate <= local_after:
                candidate_date += timedelta(days=7)
                candidate = datetime.combine(
                    candidate_date, execution_time, tzinfo=zone
                )

        elif schedule.frequency == "monthly":
            year = local_after.year
            month = local_after.month

            while True:
                day = min(
                    schedule.day_of_month,
                    calendar.monthrange(year, month)[1]
                )

                candidate = datetime.combine(
                    date(year, month, day),
                    execution_time,
                    tzinfo=zone
                )

                if candidate > local_after:
                    break

                year, month = cls._next_month(year, month)

        elif schedule.frequency == "yearly":
            year = local_after.year

            while True:
                day = min(
                    schedule.day_of_month,
                    calendar.monthrange(
                        year, schedule.month_of_year
                    )[1]
                )

                candidate = datetime.combine(
                    date(year, schedule.month_of_year, day),
                    execution_time,
                    tzinfo=zone
                )

                if candidate > local_after:
                    break

                year += 1

        else:
            raise SplitServiceError(
                "Unsupported scheduled splitting frequency."
            )

        return candidate.astimezone(timezone.utc)

    def _claim_due_scheduled_deposits(
        self,
        db: Session,
        now: datetime,
        batch_size: int = SCHEDULED_DEPOSIT_BATCH_SIZE
    ):
        stale_before = now - SCHEDULED_DEPOSIT_LEASE

        rows = db.scalars(
            select(ScheduledDeposit)
            .where(
                or_(
                    (
                        (ScheduledDeposit.status == "pending")
                        & (ScheduledDeposit.scheduled_for <= now)
                    ),
                    (
                        (ScheduledDeposit.status == "processing")
                        & (
                            (ScheduledDeposit.processing_started_at <= stale_before)
                            | (
                                ScheduledDeposit.processing_started_at.is_(None)
                            )
                        )
                    )
                )
            )
            .order_by(
                ScheduledDeposit.scheduled_for.asc(),
                ScheduledDeposit.created_at.asc()
            )
            .limit(batch_size)
            .with_for_update(skip_locked=True)
        ).all()

        claimed_ids = []

        for row in rows:
            row.status = "processing"
            row.processing_started_at = now
            row.error_message = None
            claimed_ids.append(row.id)

        if claimed_ids:
            db.commit()

        return claimed_ids

    async def _execute_scheduled_deposit(
        self,
        db: Session,
        scheduled_deposit_id: uuid.UUID
    ):
        row = db.scalar(
            select(ScheduledDeposit)
            .where(ScheduledDeposit.id == scheduled_deposit_id)
            .with_for_update()
        )

        if row is None:
            db.rollback()
            return "missing"

        deposit_id = row.deposit_id
        user_id = row.user_id
        amount = Decimal(str(row.amount))

        try:
            result = await self.execute_split(
                db=db,
                user_id=user_id,
                source_reference=f"deposit_{deposit_id.hex}",
                total_amount=amount
            )

            # execute_split commits its own work. Reload the queue row.
            row = db.scalar(
                select(ScheduledDeposit)
                .where(ScheduledDeposit.id == scheduled_deposit_id)
                .with_for_update()
            )

            if row is None:
                db.rollback()
                return "missing"

            split_run_id = result.get("split_run_id")

            if split_run_id:
                row.split_run_id = uuid.UUID(str(split_run_id))

            split_status = result.get("status")

            if split_status == "completed":
                row.status = "completed"
                row.processed_at = self._scheduled_utc_now()
                row.processing_started_at = None
                row.error_message = None

            elif split_status == "failed":
                row.status = "failed"
                row.processed_at = self._scheduled_utc_now()
                row.processing_started_at = None
                row.error_message = "Split execution failed."

            else:
                row.status = "processing"
                row.processing_started_at = self._scheduled_utc_now()

            db.commit()
            return row.status

        except Exception as exc:
            db.rollback()

            logger.exception(
                "Scheduled deposit execution failed: %s",
                scheduled_deposit_id
            )

            row = db.scalar(
                select(ScheduledDeposit)
                .where(ScheduledDeposit.id == scheduled_deposit_id)
                .with_for_update()
            )

            if row is not None:
                row.status = "pending"
                row.processing_started_at = None
                row.error_message = str(exc)[:1000]
                db.commit()

            return "error"

    def _sync_scheduled_deposit_statuses(self, db: Session):
        rows = db.execute(
            select(ScheduledDeposit, SplitRun)
            .join(
                SplitRun,
                ScheduledDeposit.split_run_id == SplitRun.id
            )
            .where(ScheduledDeposit.status == "processing")
        ).all()

        updated = 0

        for scheduled_deposit, split_run in rows:
            if split_run.status == "completed":
                scheduled_deposit.status = "completed"
                scheduled_deposit.processed_at = (
                    self._scheduled_utc_now()
                )
                scheduled_deposit.processing_started_at = None
                scheduled_deposit.error_message = None
                updated += 1

            elif split_run.status == "failed":
                scheduled_deposit.status = "failed"
                scheduled_deposit.processed_at = (
                    self._scheduled_utc_now()
                )
                scheduled_deposit.processing_started_at = None
                scheduled_deposit.error_message = (
                    "Split execution failed."
                )
                updated += 1

        if updated:
            db.commit()

        return updated

    def _advance_due_pay_schedules(self, db: Session, now):
        schedules = db.scalars(
            select(PaySchedule)
            .where(
                PaySchedule.mode == "scheduled",
                PaySchedule.is_active.is_(True),
                PaySchedule.next_execution_at <= now
            )
            .with_for_update(skip_locked=True)
        ).all()

        advanced = 0

        for schedule in schedules:
            previous_execution = schedule.next_execution_at

            schedule.last_execution_at = previous_execution

            schedule.next_execution_at = (
                self._calculate_next_schedule_execution(
                    schedule,
                    now
                )
            )

            advanced += 1

        if advanced:
            db.commit()

        return advanced

    async def execute_due_scheduled_deposits(
        self,
        db: Session,
        batch_size: int = SCHEDULED_DEPOSIT_BATCH_SIZE,
        now: datetime | None = None
    ):
        """
        Execute deposits whose scheduled execution time has arrived.

        Every deposit is passed separately to execute_split().
        Existing split runs are reused through their unique source reference.
        """

        now = self._scheduled_as_utc(
            now or self._scheduled_utc_now()
        )

        synced = self._sync_scheduled_deposit_statuses(db)

        claimed_ids = self._claim_due_scheduled_deposits(
            db=db,
            now=now,
            batch_size=batch_size
        )

        counts = {
            "claimed": len(claimed_ids),
            "completed": 0,
            "processing": 0,
            "failed": 0,
            "errors": 0,
            "missing": 0
        }

        for scheduled_deposit_id in claimed_ids:
            status = await self._execute_scheduled_deposit(
                db,
                scheduled_deposit_id
            )

            if status in counts:
                counts[status] += 1
            else:
                counts["errors"] += 1

        counts["synced"] = synced

        counts["schedules_advanced"] = (
            self._advance_due_pay_schedules(db, now)
        )

        return counts
