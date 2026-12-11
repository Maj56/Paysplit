
"""link ledger accounts to wallets

Revision ID: c8c103cea4f2
Revises: 39f490a136b4
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c8c103cea4f2"
down_revision: Union[str, Sequence[str], None] = "39f490a136b4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "ledger_accounts",
        sa.Column("wallet_id", sa.UUID(), nullable=True)
    )

    op.create_foreign_key(
        "fk_ledger_accounts_wallet_id_wallets",
        "ledger_accounts",
        "wallets",
        ["wallet_id"],
        ["id"],
        ondelete="CASCADE"
    )

    op.create_unique_constraint(
        "uq_ledger_accounts_wallet_id",
        "ledger_accounts",
        ["wallet_id"]
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_ledger_accounts_wallet_id",
        "ledger_accounts",
        type_="unique"
    )

    op.drop_constraint(
        "fk_ledger_accounts_wallet_id_wallets",
        "ledger_accounts",
        type_="foreignkey"
    )

    op.drop_column("ledger_accounts", "wallet_id")
