"""add_portfolio_label

Adds the display name freelancers choose for their portfolio link.

Revision ID: d7a3e5f9c2b1
Revises: c6e2f8a1b7d4
Create Date: 2026-12-22 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'd7a3e5f9c2b1'
down_revision: Union[str, Sequence[str], None] = 'c6e2f8a1b7d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE profiles ADD COLUMN IF NOT EXISTS portfolio_label VARCHAR(60) NULL")


def downgrade() -> None:
    op.execute("ALTER TABLE profiles DROP COLUMN IF EXISTS portfolio_label")
