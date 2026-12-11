
"""add journal entry status constraint

Revision ID: 80fc85c0fbbf
Revises: 795b5aa282b0
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "80fc85c0fbbf"
down_revision: Union[str, Sequence[str], None] = "795b5aa282b0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.create_check_constraint(
        "check_journal_entry_status",
        "journal_entries",
        "status IN ('pending', 'posted', 'failed')"
    )

    op.alter_column(
        "journal_entries",
        "status",
        existing_type=sa.String(length=20),
        server_default="pending",
        existing_nullable=False
    )


def downgrade() -> None:

    op.alter_column(
        "journal_entries",
        "status",
        existing_type=sa.String(length=20),
        server_default=None,
        existing_nullable=False
    )

    op.drop_constraint(
        "check_journal_entry_status",
        "journal_entries",
        type_="check"
    )
