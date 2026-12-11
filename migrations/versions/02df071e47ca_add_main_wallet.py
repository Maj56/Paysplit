
"""add main wallet

Revision ID: 02df071e47ca
Revises: b4549b5f8de9
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "02df071e47ca"
down_revision: Union[str, Sequence[str], None] = "b4549b5f8de9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    # Identify one existing NGN wallet per user as their main wallet.
    # Users without an NGN wallet will receive one below.
    op.add_column(
        "wallets",
        sa.Column(
            "is_main",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false()
        )
    )

    connection = op.get_bind()

    # Promote the oldest NGN wallet for each user.
    connection.execute(sa.text("""
        UPDATE wallets
        SET is_main = TRUE
        WHERE id IN (
            SELECT DISTINCT ON (user_id) id
            FROM wallets
            WHERE currency = 'NGN'
            ORDER BY user_id, created_at ASC, id ASC
        )
    """))

    # Create a main NGN wallet for users without one.
    connection.execute(sa.text("""
        INSERT INTO wallets (
            id,
            user_id,
            name,
            balance,
            currency,
            is_main,
            created_at
        )
        SELECT
            gen_random_uuid(),
            users.id,
            'Main Wallet',
            0.00,
            'NGN',
            TRUE,
            now()
        FROM users
        WHERE NOT EXISTS (
            SELECT 1
            FROM wallets
            WHERE wallets.user_id = users.id
              AND wallets.is_main = TRUE
        )
    """))

    # Create missing ledger accounts for all main wallets.
    connection.execute(sa.text("""
        INSERT INTO ledger_accounts (
            id,
            user_id,
            wallet_id,
            name,
            account_type,
            normal_balance,
            balance_kobo,
            currency,
            created_at
        )
        SELECT
            gen_random_uuid(),
            wallets.user_id,
            wallets.id,
            wallets.name || ' Ledger',
            'wallet',
            'credit',
            0,
            wallets.currency,
            now()
        FROM wallets
        WHERE wallets.is_main = TRUE
          AND NOT EXISTS (
              SELECT 1
              FROM ledger_accounts
              WHERE ledger_accounts.wallet_id = wallets.id
          )
    """))

    # Enforce at most one main wallet per user.
    op.create_index(
        "uq_wallets_one_main_per_user",
        "wallets",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("is_main = TRUE")
    )


def downgrade() -> None:

    op.drop_index(
        "uq_wallets_one_main_per_user",
        table_name="wallets"
    )

    op.drop_column("wallets", "is_main")
