"""preserve compatibility with existing Render revision

Revision ID: 02df071e47ca
Revises:
"""

from typing import Sequence, Union

revision: str = "02df071e47ca"
down_revision: Union[str, Sequence[str], None] = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass