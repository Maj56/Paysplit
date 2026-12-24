
"""track transfer submission attempts

Revision ID: d56bd875b64b
Revises: d38fbd62077c
Create Date: 2026-12-21 16:28:58.369576

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd56bd875b64b'
down_revision: Union[str, Sequence[str], None] = 'd38fbd62077c'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add the field with a safe default for new records.
    op.add_column(
        "transactions",
        sa.Column(
            "transfer_submission_attempted",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False
        )
    )

    # Conservatively protect every historical transaction from
    # accidental automatic resubmission.
    op.execute(
        sa.text(
            "UPDATE transactions "
            "SET transfer_submission_attempted = TRUE"
        )
    )


def downgrade() -> None:
    op.drop_column(
        "transactions",
        "transfer_submission_attempted"
    )
