
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.ledger_account import LedgerAccount
from app.models.journal_entry import JournalEntry
from app.models.ledger_entry import LedgerEntry


class LedgerServiceError(Exception):
    pass


class LedgerService:

    @staticmethod
    def post_journal(
        db: Session,
        reference: str,
        description: str,
        entries: list[dict],
        split_run_id: UUID | None = None
    ) -> JournalEntry:

        if not reference or len(reference) > 150:
            raise LedgerServiceError(
                "A valid journal reference is required."
            )

        if not description or len(description) > 255:
            raise LedgerServiceError(
                "A valid journal description is required."
            )

        if not isinstance(entries, list) or len(entries) < 2:
            raise LedgerServiceError(
                "A journal requires at least two ledger entries."
            )

        existing = db.scalar(
            select(JournalEntry).where(
                JournalEntry.reference == reference
            )
        )

        if existing is not None:
            raise LedgerServiceError(
                "This journal reference has already been used."
            )

        total_debits = 0
        total_credits = 0
        account_ids = set()

        for entry in entries:

            if not isinstance(entry, dict):
                raise LedgerServiceError(
                    "Invalid ledger entry."
                )

            account_id = entry.get("ledger_account_id")
            entry_type = entry.get("entry_type")
            amount = entry.get("amount_kobo")

            if not isinstance(account_id, UUID):
                raise LedgerServiceError(
                    "Invalid ledger account ID."
                )

            if entry_type not in ("debit", "credit"):
                raise LedgerServiceError(
                    "Entry type must be debit or credit."
                )

            if (
                isinstance(amount, bool)
                or not isinstance(amount, int)
                or amount <= 0
            ):
                raise LedgerServiceError(
                    "Ledger amounts must be positive integer kobo."
                )

            if amount > 9223372036854775807:
                raise LedgerServiceError(
                    "Ledger amount exceeds the supported limit."
                )

            account_ids.add(account_id)

            if entry_type == "debit":
                total_debits += amount
            else:
                total_credits += amount

        if total_debits != total_credits:
            raise LedgerServiceError(
                "Journal is unbalanced. Total debits must equal credits."
            )

        if total_debits > 9223372036854775807:
            raise LedgerServiceError(
                "Journal total exceeds the supported limit."
            )

        statement = (
            select(LedgerAccount)
            .where(LedgerAccount.id.in_(account_ids))
            .order_by(LedgerAccount.id)
            .with_for_update()
        )

        accounts = db.scalars(statement).all()

        account_map = {
            account.id: account
            for account in accounts
        }

        if len(account_map) != len(account_ids):
            raise LedgerServiceError(
                "One or more ledger accounts do not exist."
            )

        currencies = {
            account.currency
            for account in accounts
        }

        if len(currencies) != 1:
            raise LedgerServiceError(
                "All journal accounts must use the same currency."
            )

        for account in accounts:

            if account.normal_balance not in ("debit", "credit"):
                raise LedgerServiceError(
                    f"Invalid normal balance for account {account.id}."
                )

        updated_balances = {
            account.id: account.balance_kobo
            for account in accounts
        }

        for entry in entries:

            account = account_map[
                entry["ledger_account_id"]
            ]

            amount = entry["amount_kobo"]
            entry_type = entry["entry_type"]

            if entry_type == account.normal_balance:
                new_balance = (
                    updated_balances[account.id] + amount
                )
            else:
                new_balance = (
                    updated_balances[account.id] - amount
                )

            if new_balance < 0:
                raise LedgerServiceError(
                    f"Insufficient balance in ledger account "
                    f"'{account.name}'."
                )

            if new_balance > 9223372036854775807:
                raise LedgerServiceError(
                    "Ledger balance exceeds the supported limit."
                )

            updated_balances[account.id] = new_balance

        journal = JournalEntry(
            split_run_id=split_run_id,
            reference=reference,
            description=description,
            status="posted"
        )

        db.add(journal)
        db.flush()

        for entry in entries:

            ledger_entry = LedgerEntry(
                journal_entry_id=journal.id,
                ledger_account_id=entry["ledger_account_id"],
                entry_type=entry["entry_type"],
                amount_kobo=entry["amount_kobo"]
            )

            db.add(ledger_entry)

        for account in accounts:
            account.balance_kobo = updated_balances[account.id]

        db.flush()

        return journal
