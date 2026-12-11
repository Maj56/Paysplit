
"""add email verification status

Revision ID: 876b85fde1c3
Revises: 17ce197d067a
"""

from alembic import op
import sqlalchemy as sa


revision = "876b85fde1c3"
down_revision = "17ce197d067a"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column(
            "is_email_verified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false()
        )
    )


def downgrade():
    op.drop_column("users", "is_email_verified")
