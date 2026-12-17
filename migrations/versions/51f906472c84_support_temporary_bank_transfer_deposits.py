
"""support temporary bank transfer deposits

Revision ID: 51f906472c84
Revises: 570580e3cfa1
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "51f906472c84"
down_revision: Union[str, Sequence[str], None] = "570580e3cfa1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A pending temporary transfer has no dedicated account yet.
    op.alter_column(
        "deposits",
        "dedicated_account_id",
        existing_type=sa.UUID(),
        nullable=True,
    )

    # These are populated only after Flutterwave verifies payment.
    op.alter_column(
        "deposits",
        "provider_transaction_id",
        existing_type=sa.String(length=100),
        nullable=True,
    )

    op.alter_column(
        "deposits",
        "provider_reference",
        existing_type=sa.String(length=150),
        nullable=True,
    )

    # Server-generated reference used to identify a pending payment.
    op.add_column(
        "deposits",
        sa.Column(
            "payment_reference",
            sa.String(length=150),
            nullable=True,
        ),
    )

    op.create_unique_constraint(
        "uq_deposits_payment_reference",
        "deposits",
        ["payment_reference"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_deposits_payment_reference",
        "deposits",
        type_="unique",
    )

    op.drop_column("deposits", "payment_reference")

    op.alter_column(
        "deposits",
        "provider_reference",
        existing_type=sa.String(length=150),
        nullable=False,
    )

    op.alter_column(
        "deposits",
        "provider_transaction_id",
        existing_type=sa.String(length=100),
        nullable=False,
    )

    op.alter_column(
        "deposits",
        "dedicated_account_id",
        existing_type=sa.UUID(),
        nullable=False,
    )
