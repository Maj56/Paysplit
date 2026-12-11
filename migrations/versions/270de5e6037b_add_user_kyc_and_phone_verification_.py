
"""Add user KYC and phone verification fields

Revision ID: 270de5e6037b
Revises: f81d3a165d19
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '270de5e6037b'
down_revision: Union[str, Sequence[str], None] = 'f81d3a165d19'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:

    op.add_column(
        'users',
        sa.Column('full_name', sa.String(length=255), nullable=True)
    )

    op.add_column(
        'users',
        sa.Column('phone_number', sa.String(length=20), nullable=True)
    )

    op.add_column(
        'users',
        sa.Column(
            'phone_verified',
            sa.Boolean(),
            nullable=False,
            server_default=sa.false()
        )
    )

    op.add_column(
        'users',
        sa.Column(
            'kyc_status',
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'not_started'")
        )
    )

    op.add_column(
        'users',
        sa.Column('kyc_provider', sa.String(length=100), nullable=True)
    )

    op.add_column(
        'users',
        sa.Column('kyc_reference', sa.String(length=255), nullable=True)
    )

    op.add_column(
        'users',
        sa.Column(
            'kyc_verified_at',
            sa.DateTime(timezone=True),
            nullable=True
        )
    )

    op.create_unique_constraint(
        'uq_users_phone_number',
        'users',
        ['phone_number']
    )


def downgrade() -> None:

    op.drop_constraint(
        'uq_users_phone_number',
        'users',
        type_='unique'
    )

    op.drop_column('users', 'kyc_verified_at')
    op.drop_column('users', 'kyc_reference')
    op.drop_column('users', 'kyc_provider')
    op.drop_column('users', 'kyc_status')
    op.drop_column('users', 'phone_verified')
    op.drop_column('users', 'phone_number')
    op.drop_column('users', 'full_name')
