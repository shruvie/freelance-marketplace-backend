"""add_onboarding_lifecycle_fields

Revision ID: 9f347cea7cb7
Revises: 63a878682520
Create Date: 2026-11-05 03:00:02.682313

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9f347cea7cb7'
down_revision: Union[str, Sequence[str], None] = '63a878682520'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema safely with IF NOT EXISTS."""
    op.execute("""
        ALTER TABLE users ADD COLUMN IF NOT EXISTS onboarding_status VARCHAR DEFAULT 'NOT_STARTED' NOT NULL;
        ALTER TABLE users ADD COLUMN IF NOT EXISTS onboarding_step INTEGER DEFAULT 1 NOT NULL;
        ALTER TABLE users ADD COLUMN IF NOT EXISTS onboarding_completed_at TIMESTAMP WITH TIME ZONE;
        ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified_at TIMESTAMP WITH TIME ZONE;
    """)

    # Mark existing users as completed ONLY if reliable evidence exists that required onboarding profile data was completed
    op.execute("""
        UPDATE users 
        SET onboarding_status = 'COMPLETED', 
            onboarding_step = 7, 
            onboarding_completed_at = NOW()
        WHERE id IN (
            SELECT u.id FROM users u 
            JOIN profiles p ON p.user_id = u.id 
            WHERE (u.role = 'freelancer' AND p.title IS NOT NULL AND p.skills IS NOT NULL AND array_length(p.skills, 1) > 0)
               OR (u.role = 'client' AND p.company_name IS NOT NULL)
        );
    """)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("""
        ALTER TABLE users DROP COLUMN IF EXISTS email_verified_at;
        ALTER TABLE users DROP COLUMN IF EXISTS onboarding_completed_at;
        ALTER TABLE users DROP COLUMN IF EXISTS onboarding_step;
        ALTER TABLE users DROP COLUMN IF EXISTS onboarding_status;
    """)
