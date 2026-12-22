"""add_profile_showcase_fields

Adds freelancer profile showcase data edited on the profile page:
professional work experience, self-added past projects and a banner image.

Revision ID: c6e2f8a1b7d4
Revises: b4c9d2e1f3a5
Create Date: 2026-12-22 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c6e2f8a1b7d4'
down_revision: Union[str, Sequence[str], None] = 'b4c9d2e1f3a5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE profiles
        ADD COLUMN IF NOT EXISTS work_experience JSONB NULL,
        ADD COLUMN IF NOT EXISTS past_projects JSONB NULL,
        ADD COLUMN IF NOT EXISTS banner_image VARCHAR NULL
    """)


def downgrade() -> None:
    op.execute("""
        ALTER TABLE profiles
        DROP COLUMN IF EXISTS banner_image,
        DROP COLUMN IF EXISTS past_projects,
        DROP COLUMN IF EXISTS work_experience
    """)
