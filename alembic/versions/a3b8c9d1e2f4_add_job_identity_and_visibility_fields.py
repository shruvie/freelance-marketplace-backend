"""add_job_identity_and_visibility_fields

Revision ID: a3b8c9d1e2f4
Revises: 9f347cea7cb7
Create Date: 2026-12-14 20:45:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a3b8c9d1e2f4'
down_revision: Union[str, Sequence[str], None] = '9f347cea7cb7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE profiles
        ADD COLUMN IF NOT EXISTS is_company_public BOOLEAN NOT NULL DEFAULT TRUE;

        ALTER TABLE projects
        ADD COLUMN IF NOT EXISTS budget_type VARCHAR NOT NULL DEFAULT 'fixed',
        ADD COLUMN IF NOT EXISTS hourly_min DOUBLE PRECISION NULL,
        ADD COLUMN IF NOT EXISTS hourly_max DOUBLE PRECISION NULL,
        ADD COLUMN IF NOT EXISTS experience_level VARCHAR NULL,
        ADD COLUMN IF NOT EXISTS estimated_duration VARCHAR NULL,
        ADD COLUMN IF NOT EXISTS skills VARCHAR[] NULL,
        ADD COLUMN IF NOT EXISTS is_company_confidential BOOLEAN NOT NULL DEFAULT FALSE;

        CREATE TABLE IF NOT EXISTS project_reports (
            id SERIAL PRIMARY KEY,
            project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
            reporter_id INTEGER NULL REFERENCES users(id) ON DELETE SET NULL,
            reason VARCHAR NOT NULL,
            details TEXT NULL,
            created_at TIMESTAMPTZ DEFAULT NOW()
        );
    """)


def downgrade() -> None:
    op.execute("""
        DROP TABLE IF EXISTS project_reports;
        ALTER TABLE projects
        DROP COLUMN IF EXISTS is_company_confidential,
        DROP COLUMN IF EXISTS skills,
        DROP COLUMN IF EXISTS estimated_duration,
        DROP COLUMN IF EXISTS experience_level,
        DROP COLUMN IF EXISTS hourly_max,
        DROP COLUMN IF EXISTS hourly_min,
        DROP COLUMN IF EXISTS budget_type;
        ALTER TABLE profiles DROP COLUMN IF EXISTS is_company_public;
    """)
