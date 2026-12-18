
"""add flutterwave bank code to beneficiaries

Revision ID: 237c14ddf1e7
Revises: 51f906472c84
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "237c14ddf1e7"
down_revision: Union[str, Sequence[str], None] = "51f906472c84"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "beneficiaries",
        sa.Column(
            "flutterwave_bank_code",
            sa.String(length=20),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column(
        "beneficiaries",
        "flutterwave_bank_code",
    )
