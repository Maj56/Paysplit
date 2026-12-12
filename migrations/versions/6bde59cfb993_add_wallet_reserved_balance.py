
"""add wallet reserved balance

Revision ID: 6bde59cfb993
Revises: 2bfc54c98bfd
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "6bde59cfb993"
down_revision: Union[str, Sequence[str], None] = "2bfc54c98bfd"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Find and remove the existing wallet foreign key regardless
    # of its historical constraint name.
    op.execute("""
        DO $$
        DECLARE
            constraint_name TEXT;
        BEGIN
            SELECT conname
            INTO constraint_name
            FROM pg_constraint
            WHERE conrelid = 'ledger_accounts'::regclass
              AND confrelid = 'wallets'::regclass
              AND contype = 'f'
              AND conkey = ARRAY[
                  (
                      SELECT attnum
                      FROM pg_attribute
                      WHERE attrelid = 'ledger_accounts'::regclass
                        AND attname = 'wallet_id'
                  )
              ]::smallint[];

            IF constraint_name IS NULL THEN
                RAISE EXCEPTION
                    'Wallet foreign key on ledger_accounts was not found';
            END IF;

            EXECUTE format(
                'ALTER TABLE ledger_accounts DROP CONSTRAINT %I',
                constraint_name
            );
        END $$;
    """)

    # Recreate the wallet foreign key with the required behavior.
    op.create_foreign_key(
        "fk_ledger_accounts_wallet_id_wallets",
        "ledger_accounts",
        "wallets",
        ["wallet_id"],
        ["id"],
        ondelete="RESTRICT"
    )

    # Normalize the legacy unique constraint name.
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'ledger_accounts'::regclass
                  AND conname = 'ledger_accounts_wallet_id_key'
            )
            AND NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'ledger_accounts'::regclass
                  AND conname = 'uq_ledger_accounts_wallet_id'
            ) THEN
                ALTER TABLE ledger_accounts
                RENAME CONSTRAINT ledger_accounts_wallet_id_key
                TO uq_ledger_accounts_wallet_id;

            ELSIF NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'ledger_accounts'::regclass
                  AND conname = 'uq_ledger_accounts_wallet_id'
            ) THEN
                ALTER TABLE ledger_accounts
                ADD CONSTRAINT uq_ledger_accounts_wallet_id
                UNIQUE (wallet_id);
            END IF;
        END $$;
    """)

    # Ensure a user can have only one main wallet.
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS
        uq_wallets_one_main_per_user
        ON wallets (user_id)
        WHERE is_main = TRUE
    """)

    # Add reserved balance tracking.
    op.add_column(
        "wallets",
        sa.Column(
            "reserved_balance",
            sa.Numeric(18, 2),
            server_default="0.00",
            nullable=False
        )
    )

    op.create_check_constraint(
        "check_wallet_reserved_balance_nonnegative",
        "wallets",
        "reserved_balance >= 0"
    )

    op.create_check_constraint(
        "check_wallet_reserved_not_above_balance",
        "wallets",
        "reserved_balance <= balance"
    )


def downgrade() -> None:
    op.drop_constraint(
        "check_wallet_reserved_not_above_balance",
        "wallets",
        type_="check"
    )

    op.drop_constraint(
        "check_wallet_reserved_balance_nonnegative",
        "wallets",
        type_="check"
    )

    op.drop_column("wallets", "reserved_balance")

    op.execute("""
        DROP INDEX IF EXISTS uq_wallets_one_main_per_user
    """)

    # Restore the legacy unique constraint name.
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'ledger_accounts'::regclass
                  AND conname = 'uq_ledger_accounts_wallet_id'
            )
            AND NOT EXISTS (
                SELECT 1
                FROM pg_constraint
                WHERE conrelid = 'ledger_accounts'::regclass
                  AND conname = 'ledger_accounts_wallet_id_key'
            ) THEN
                ALTER TABLE ledger_accounts
                RENAME CONSTRAINT uq_ledger_accounts_wallet_id
                TO ledger_accounts_wallet_id_key;
            END IF;
        END $$;
    """)

    op.drop_constraint(
        "fk_ledger_accounts_wallet_id_wallets",
        "ledger_accounts",
        type_="foreignkey"
    )

    op.create_foreign_key(
        "fk_ledger_accounts_wallet_id_wallets",
        "ledger_accounts",
        "wallets",
        ["wallet_id"],
        ["id"],
        ondelete="CASCADE"
    )
