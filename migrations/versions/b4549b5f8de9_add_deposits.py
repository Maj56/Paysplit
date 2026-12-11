
"""add deposits

Revision ID: b4549b5f8de9
Revises: c8c103cea4f2
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b4549b5f8de9"
down_revision: Union[str, Sequence[str], None] = "c8c103cea4f2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "deposits",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("dedicated_account_id", sa.UUID(), nullable=False),
        sa.Column(
            "provider",
            sa.String(length=30),
            server_default="flutterwave",
            nullable=False
        ),
        sa.Column(
            "provider_transaction_id",
            sa.String(length=100),
            nullable=False
        ),
        sa.Column(
            "provider_reference",
            sa.String(length=150),
            nullable=False
        ),
        sa.Column(
            "amount",
            sa.Numeric(precision=18, scale=2),
            nullable=False
        ),
        sa.Column(
            "currency",
            sa.String(length=3),
            server_default="NGN",
            nullable=False
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="pending",
            nullable=False
        ),
        sa.Column(
            "verified_at",
            sa.DateTime(timezone=True),
            nullable=True
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'successful', 'failed')",
            name="check_deposit_status"
        ),
        sa.CheckConstraint(
            "amount > 0",
            name="check_deposit_amount_positive"
        ),
        sa.ForeignKeyConstraint(
            ["dedicated_account_id"],
            ["dedicated_accounts.id"]
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"]
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider_reference",
            name="uq_deposits_provider_reference"
        ),
        sa.UniqueConstraint(
            "provider_transaction_id",
            name="uq_deposits_provider_transaction_id"
        )
    )

    op.create_index(
        "ix_deposits_dedicated_account_id",
        "deposits",
        ["dedicated_account_id"],
        unique=False
    )

    op.create_index(
        "ix_deposits_user_id",
        "deposits",
        ["user_id"],
        unique=False
    )


def downgrade() -> None:
    op.drop_index(
        "ix_deposits_user_id",
        table_name="deposits"
    )

    op.drop_index(
        "ix_deposits_dedicated_account_id",
        table_name="deposits"
    )

    op.drop_table("deposits")
