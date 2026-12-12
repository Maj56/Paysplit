
"""track payout reservations

Revision ID: 570580e3cfa1
Revises: 6bde59cfb993
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "570580e3cfa1"
down_revision: Union[str, Sequence[str], None] = "6bde59cfb993"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "transactions",
        sa.Column("wallet_id", sa.UUID(), nullable=True)
    )

    op.add_column(
        "transactions",
        sa.Column(
            "reservation_status",
            sa.String(length=20),
            server_default="not_reserved",
            nullable=False
        )
    )

    op.create_index(
        "ix_transactions_wallet_id",
        "transactions",
        ["wallet_id"],
        unique=False
    )

    op.create_foreign_key(
        "fk_transactions_wallet_id_wallets",
        "transactions",
        "wallets",
        ["wallet_id"],
        ["id"],
        ondelete="RESTRICT"
    )

    op.create_check_constraint(
        "check_transaction_reservation_status",
        "transactions",
        "reservation_status IN "
        "('not_reserved', 'reserved', 'settled', 'released')"
    )

    op.create_check_constraint(
        "check_transaction_reserved_wallet",
        "transactions",
        "reservation_status != 'reserved' OR wallet_id IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_constraint(
        "check_transaction_reserved_wallet",
        "transactions",
        type_="check"
    )

    op.drop_constraint(
        "check_transaction_reservation_status",
        "transactions",
        type_="check"
    )

    op.drop_constraint(
        "fk_transactions_wallet_id_wallets",
        "transactions",
        type_="foreignkey"
    )

    op.drop_index(
        "ix_transactions_wallet_id",
        table_name="transactions"
    )

    op.drop_column("transactions", "reservation_status")
    op.drop_column("transactions", "wallet_id")
