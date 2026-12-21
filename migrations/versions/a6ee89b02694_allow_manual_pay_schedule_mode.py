
"""allow manual pay schedule mode

Revision ID: a6ee89b02694
Revises: 7408c8fa3c03
"""

from typing import Sequence, Union

from alembic import op


revision: str = "a6ee89b02694"
down_revision: Union[str, Sequence[str], None] = "7408c8fa3c03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_constraint(
        "check_pay_schedule_mode",
        "pay_schedules",
        type_="check",
    )

    op.create_check_constraint(
        "check_pay_schedule_mode",
        "pay_schedules",
        "mode IN ('immediate', 'scheduled', 'manual')",
    )

    op.drop_constraint(
        "check_pay_schedule_mode_frequency",
        "pay_schedules",
        type_="check",
    )

    op.create_check_constraint(
        "check_pay_schedule_mode_frequency",
        "pay_schedules",
        """
        (mode = 'scheduled' AND frequency IS NOT NULL)
        OR
        (mode IN ('immediate', 'manual') AND frequency IS NULL)
        """,
    )


def downgrade() -> None:
    op.drop_constraint(
        "check_pay_schedule_mode_frequency",
        "pay_schedules",
        type_="check",
    )

    op.create_check_constraint(
        "check_pay_schedule_mode_frequency",
        "pay_schedules",
        """
        (mode = 'immediate' AND frequency IS NULL)
        OR
        (mode = 'scheduled' AND frequency IS NOT NULL)
        """,
    )

    op.drop_constraint(
        "check_pay_schedule_mode",
        "pay_schedules",
        type_="check",
    )

    op.create_check_constraint(
        "check_pay_schedule_mode",
        "pay_schedules",
        "mode IN ('immediate', 'scheduled')",
    )
