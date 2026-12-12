
"""create complete schema baseline

Revision ID: 2bfc54c98bfd
Revises: 02df071e47ca
Create Date: 2026-12-11 17:12:29.945692
"""

from typing import Sequence, Union

from alembic import op, context
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "2bfc54c98bfd"
down_revision: Union[str, Sequence[str], None] = "02df071e47ca"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Create the complete schema on fresh databases.

    Existing databases that already contain the application schema
    skip baseline creation to avoid duplicate-table errors.
    """

    if not context.is_offline_mode():
        bind = op.get_bind()

        if sa.inspect(bind).has_table("users"):
            return

    op.create_table(
        "users",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_email_verified", sa.Boolean(), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=True),
        sa.Column("phone_number", sa.String(length=20), nullable=True),
        sa.Column("kyc_status", sa.String(length=20), nullable=False),
        sa.Column("kyc_provider", sa.String(length=100), nullable=True),
        sa.Column("kyc_reference", sa.String(length=255), nullable=True),
        sa.Column("kyc_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "kyc_status IN ('not_started', 'pending', 'verified', 'rejected', 'review')",
            name="check_user_kyc_status",
        ),
        sa.CheckConstraint(
            "email = lower(email)",
            name="check_user_email_lowercase",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    op.create_table(
        "beneficiaries",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("bank_name", sa.String(length=100), nullable=False),
        sa.Column("account_number", sa.String(length=20), nullable=False),
        sa.Column("account_name", sa.String(length=150), nullable=False),
        sa.Column("bank_code", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_beneficiaries_user_id"),
        "beneficiaries",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "dedicated_accounts",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("provider_reference", sa.String(length=255), nullable=True),
        sa.Column("provider_customer_id", sa.String(length=255), nullable=True),
        sa.Column("account_number", sa.String(length=20), nullable=True),
        sa.Column("account_name", sa.String(length=255), nullable=True),
        sa.Column("bank_name", sa.String(length=150), nullable=True),
        sa.Column("bank_code", sa.String(length=20), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'active', 'failed')",
            name="check_dedicated_account_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "account_number",
            name="uq_dedicated_account_number",
        ),
        sa.UniqueConstraint("provider_reference"),
        sa.UniqueConstraint("user_id", name="uq_dedicated_account_user"),
    )

    op.create_table(
        "email_verifications",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("otp_hash", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'verified', 'expired', 'failed', 'superseded')",
            name="check_email_verification_status",
        ),
        sa.CheckConstraint(
            "attempts >= 0 AND attempts <= 5",
            name="check_email_verification_attempts",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_email_verifications_user_id"),
        "email_verifications",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "uq_email_verification_pending_user",
        "email_verifications",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )

    op.create_table(
        "kyc_records",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("identity_type", sa.String(length=10), nullable=False),
        sa.Column("identity_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("person_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("provider", sa.String(length=100), nullable=False),
        sa.Column("provider_reference", sa.String(length=255), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "identity_type IN ('bvn', 'nin')",
            name="check_kyc_identity_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'verified', 'rejected', 'review')",
            name="check_kyc_record_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "identity_fingerprint",
            name="uq_kyc_identity_fingerprint",
        ),
    )
    op.create_index(
        "ix_kyc_records_person_fingerprint",
        "kyc_records",
        ["person_fingerprint"],
        unique=False,
    )
    op.create_index(
        "ix_kyc_records_user_created",
        "kyc_records",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        op.f("ix_kyc_records_user_id"),
        "kyc_records",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "split_runs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("source_reference", sa.String(length=150), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="NGN", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="check_split_run_status",
        ),
        sa.CheckConstraint(
            "total_amount > 0",
            name="check_split_run_amount_positive",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "source_reference",
            name="uq_user_source_reference",
        ),
    )
    op.create_index(
        op.f("ix_split_runs_user_id"),
        "split_runs",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "wallets",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("balance", sa.Numeric(precision=18, scale=2), server_default="0.00", nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="NGN", nullable=False),
        sa.Column("is_main", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "balance >= 0",
            name="check_wallet_balance_nonnegative",
        ),
        sa.CheckConstraint(
            "currency = upper(currency) AND length(currency) = 3",
            name="check_wallet_currency_format",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_wallets_user_id"),
        "wallets",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "uq_wallets_one_main_per_user",
        "wallets",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("is_main = TRUE"),
    )

    op.create_table(
        "deposits",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("dedicated_account_id", sa.UUID(), nullable=False),
        sa.Column("provider", sa.String(length=30), server_default="flutterwave", nullable=False),
        sa.Column("provider_transaction_id", sa.String(length=100), nullable=False),
        sa.Column("provider_reference", sa.String(length=150), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="NGN", nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'successful', 'failed')",
            name="check_deposit_status",
        ),
        sa.CheckConstraint(
            "amount > 0",
            name="check_deposit_amount_positive",
        ),
        sa.ForeignKeyConstraint(["dedicated_account_id"], ["dedicated_accounts.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider_reference",
            name="uq_deposits_provider_reference",
        ),
        sa.UniqueConstraint(
            "provider_transaction_id",
            name="uq_deposits_provider_transaction_id",
        ),
    )
    op.create_index(
        op.f("ix_deposits_dedicated_account_id"),
        "deposits",
        ["dedicated_account_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_deposits_user_id"),
        "deposits",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "journal_entries",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("split_run_id", sa.UUID(), nullable=True),
        sa.Column("reference", sa.String(length=150), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'posted', 'failed')",
            name="check_journal_entry_status",
        ),
        sa.ForeignKeyConstraint(["split_run_id"], ["split_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reference"),
    )
    op.create_index(
        op.f("ix_journal_entries_split_run_id"),
        "journal_entries",
        ["split_run_id"],
        unique=False,
    )

    op.create_table(
        "ledger_accounts",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=True),
        sa.Column("wallet_id", sa.UUID(), nullable=True),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("account_type", sa.String(length=30), nullable=False),
        sa.Column("normal_balance", sa.String(length=10), nullable=False),
        sa.Column("balance_kobo", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "balance_kobo >= 0",
            name="check_ledger_balance_nonnegative",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(
            ["wallet_id"],
            ["wallets.id"],
            name="fk_ledger_accounts_wallet_id_wallets",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("wallet_id", name="uq_ledger_accounts_wallet_id"),
    )
    op.create_index(
        op.f("ix_ledger_accounts_user_id"),
        "ledger_accounts",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "split_rules",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("wallet_id", sa.UUID(), nullable=True),
        sa.Column("beneficiary_id", sa.UUID(), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("allocation_type", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "allocation_type != 'percentage' OR amount <= 100",
            name="check_percentage_limit",
        ),
        sa.CheckConstraint(
            "allocation_type IN ('percentage', 'fixed')",
            name="check_allocation_type",
        ),
        sa.CheckConstraint(
            "(wallet_id IS NOT NULL AND beneficiary_id IS NULL) OR "
            "(wallet_id IS NULL AND beneficiary_id IS NOT NULL)",
            name="check_exactly_one_destination",
        ),
        sa.CheckConstraint(
            "amount > 0",
            name="check_split_amount_positive",
        ),
        sa.ForeignKeyConstraint(["beneficiary_id"], ["beneficiaries.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["wallet_id"], ["wallets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_split_rules_user_id"),
        "split_rules",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "transactions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("split_run_id", sa.UUID(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=150), nullable=False),
        sa.Column("transaction_type", sa.String(length=30), nullable=False),
        sa.Column("destination_reference", sa.String(length=150), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("provider_reference", sa.String(length=150), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'successful', 'failed')",
            name="check_transaction_status",
        ),
        sa.CheckConstraint(
            "amount > 0",
            name="check_transaction_amount_positive",
        ),
        sa.ForeignKeyConstraint(["split_run_id"], ["split_runs.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "idempotency_key",
            name="uq_transaction_idempotency_key",
        ),
        sa.UniqueConstraint("provider_reference"),
    )
    op.create_index(
        op.f("ix_transactions_split_run_id"),
        "transactions",
        ["split_run_id"],
        unique=False,
    )

    op.create_table(
        "ledger_entries",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("journal_entry_id", sa.UUID(), nullable=False),
        sa.Column("ledger_account_id", sa.UUID(), nullable=False),
        sa.Column("entry_type", sa.String(length=10), nullable=False),
        sa.Column("amount_kobo", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "entry_type IN ('debit', 'credit')",
            name="check_ledger_entry_type",
        ),
        sa.CheckConstraint(
            "amount_kobo > 0",
            name="check_ledger_entry_amount_positive",
        ),
        sa.ForeignKeyConstraint(["journal_entry_id"], ["journal_entries.id"]),
        sa.ForeignKeyConstraint(["ledger_account_id"], ["ledger_accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_ledger_entries_journal_entry_id"),
        "ledger_entries",
        ["journal_entry_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_ledger_entries_ledger_account_id"),
        "ledger_entries",
        ["ledger_account_id"],
        unique=False,
    )


def downgrade() -> None:
    """Drop the baseline schema."""

    op.drop_index(
        op.f("ix_ledger_entries_ledger_account_id"),
        table_name="ledger_entries",
    )
    op.drop_index(
        op.f("ix_ledger_entries_journal_entry_id"),
        table_name="ledger_entries",
    )
    op.drop_table("ledger_entries")

    op.drop_index(
        op.f("ix_transactions_split_run_id"),
        table_name="transactions",
    )
    op.drop_table("transactions")

    op.drop_index(
        op.f("ix_split_rules_user_id"),
        table_name="split_rules",
    )
    op.drop_table("split_rules")

    op.drop_index(
        op.f("ix_ledger_accounts_user_id"),
        table_name="ledger_accounts",
    )
    op.drop_table("ledger_accounts")

    op.drop_index(
        op.f("ix_journal_entries_split_run_id"),
        table_name="journal_entries",
    )
    op.drop_table("journal_entries")

    op.drop_index(
        op.f("ix_deposits_user_id"),
        table_name="deposits",
    )
    op.drop_index(
        op.f("ix_deposits_dedicated_account_id"),
        table_name="deposits",
    )
    op.drop_table("deposits")

    op.drop_index(
        "uq_wallets_one_main_per_user",
        table_name="wallets",
        postgresql_where=sa.text("is_main = TRUE"),
    )
    op.drop_index(op.f("ix_wallets_user_id"), table_name="wallets")
    op.drop_table("wallets")

    op.drop_index(
        op.f("ix_split_runs_user_id"),
        table_name="split_runs",
    )
    op.drop_table("split_runs")

    op.drop_index(
        op.f("ix_kyc_records_user_id"),
        table_name="kyc_records",
    )
    op.drop_index("ix_kyc_records_user_created", table_name="kyc_records")
    op.drop_index("ix_kyc_records_person_fingerprint", table_name="kyc_records")
    op.drop_table("kyc_records")

    op.drop_index(
        "uq_email_verification_pending_user",
        table_name="email_verifications",
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.drop_index(
        op.f("ix_email_verifications_user_id"),
        table_name="email_verifications",
    )
    op.drop_table("email_verifications")

    op.drop_table("dedicated_accounts")

    op.drop_index(
        op.f("ix_beneficiaries_user_id"),
        table_name="beneficiaries",
    )
    op.drop_table("beneficiaries")

    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
