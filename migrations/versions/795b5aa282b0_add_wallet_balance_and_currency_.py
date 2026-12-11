
"""add wallet balance and currency constraints

Revision ID: 795b5aa282b0
Revises: 66d5ea166dbd
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "795b5aa282b0"
down_revision: Union[str, Sequence[str], None] = "66d5ea166dbd"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.create_check_constraint(
        "check_wallet_balance_nonnegative",
        "wallets",
        "balance >= 0"
    )

    op.create_check_constraint(
        "check_wallet_currency_format",
        "wallets",
        "currency = upper(currency) AND length(currency) = 3"
    )

    op.alter_column(
        "wallets",
        "balance",
        existing_type=sa.Numeric(18, 2),
        server_default="0.00",
        existing_nullable=False
    )

    op.alter_column(
        "wallets",
        "currency",
        existing_type=sa.String(length=3),
        server_default="NGN",
        existing_nullable=False
    )


def downgrade() -> None:

    op.alter_column(
        "wallets",
        "currency",
        existing_type=sa.String(length=3),
        server_default=None,
        existing_nullable=False
    )

    op.alter_column(
        "wallets",
        "balance",
        existing_type=sa.Numeric(18, 2),
        server_default=None,
        existing_nullable=False
    )

    op.drop_constraint(
        "check_wallet_currency_format",
        "wallets",
        type_="check"
    )

    op.drop_constraint(
        "check_wallet_balance_nonnegative",
        "wallets",
        type_="check"
    )
