"""add_project_mandatory_skills

Adds the skills a client marks as mandatory for a project. The rule-based
suitability checker only lets freelancers who list every mandatory skill
(and meet the experience level) submit a proposal.

Revision ID: e8b4f1a6d3c2
Revises: d7a3e5f9c2b1
Create Date: 2026-12-22 20:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'e8b4f1a6d3c2'
down_revision: Union[str, Sequence[str], None] = 'd7a3e5f9c2b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TABLE projects ADD COLUMN IF NOT EXISTS mandatory_skills VARCHAR[] NULL")


def downgrade() -> None:
    op.execute("ALTER TABLE projects DROP COLUMN IF EXISTS mandatory_skills")
