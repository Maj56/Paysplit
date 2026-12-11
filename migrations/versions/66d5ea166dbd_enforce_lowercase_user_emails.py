
"""enforce lowercase user emails

Revision ID: 66d5ea166dbd
Revises: 18a97c3b3817
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "66d5ea166dbd"
down_revision: Union[str, Sequence[str], None] = "18a97c3b3817"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    connection = op.get_bind()

    duplicates = connection.execute(
        sa.text("""
            SELECT lower(email)
            FROM users
            GROUP BY lower(email)
            HAVING COUNT(*) > 1
            LIMIT 1
        """)
    ).first()

    if duplicates:
        raise RuntimeError(
            "Cannot enforce lowercase emails: "
            "duplicate email addresses exist when compared "
            "without regard to letter casing."
        )

    connection.execute(
        sa.text("""
            UPDATE users
            SET email = lower(email)
            WHERE email != lower(email)
        """)
    )

    op.create_check_constraint(
        "check_user_email_lowercase",
        "users",
        "email = lower(email)"
    )


def downgrade() -> None:
    op.drop_constraint(
        "check_user_email_lowercase",
        "users",
        type_="check"
    )
