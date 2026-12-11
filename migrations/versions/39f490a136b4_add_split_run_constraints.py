"""add split run constraints

Revision ID: 39f490a136b4
Revises: 80fc85c0fbbf
Create Date: 2026-12-11 02:42:32.990956
"""

from typing import Sequence, Union

from alembic import op


revision: str = "39f490a136b4"
down_revision: Union[str, Sequence[str], None] = "80fc85c0fbbf"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "check_split_run_amount_positive",
        "split_runs",
        "total_amount > 0"
    )

    op.create_check_constraint(
        "check_split_run_status",
        "split_runs",
        "status IN ('pending', 'processing', 'completed', 'failed')"
    )

    op.alter_column(
        "split_runs",
        "currency",
        server_default="NGN"
    )

    op.alter_column(
        "split_runs",
        "status",
        server_default="pending"
    )


def downgrade() -> None:
    op.alter_column(
        "split_runs",
        "status",
        server_default=None
    )

    op.alter_column(
        "split_runs",
        "currency",
        server_default=None
    )

    op.drop_constraint(
        "check_split_run_status",
        "split_runs",
        type_="check"
    )

    op.drop_constraint(
        "check_split_run_amount_positive",
        "split_runs",
        type_="check"
    )