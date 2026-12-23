"""inr_and_cashfree_split

Switches the marketplace to Indian rupees and adds the fields used by
Cashfree Easy Split payments:
  - existing USD money records are relabelled INR (amounts are unchanged)
  - profiles: cashfree_vendor_id / cashfree_vendor_status (freelancer payout account)
  - payments: platform_fee / freelancer_amount / split_status (10% fee, 90% payout)

Revision ID: f2c7a9d4e6b8
Revises: e8b4f1a6d3c2
Create Date: 2026-12-22 21:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'f2c7a9d4e6b8'
down_revision: Union[str, Sequence[str], None] = 'e8b4f1a6d3c2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CURRENCY_TABLES = ("profiles", "offer_versions", "contracts", "contract_versions", "payments")


def upgrade() -> None:
    for table in CURRENCY_TABLES:
        op.execute(f"UPDATE {table} SET currency = 'INR' WHERE currency = 'USD'")

    op.execute("ALTER TABLE profiles ADD COLUMN IF NOT EXISTS cashfree_vendor_id VARCHAR(50) NULL")
    op.execute("ALTER TABLE profiles ADD COLUMN IF NOT EXISTS cashfree_vendor_status VARCHAR(40) NULL")

    op.execute("ALTER TABLE payments ADD COLUMN IF NOT EXISTS platform_fee DOUBLE PRECISION NULL")
    op.execute("ALTER TABLE payments ADD COLUMN IF NOT EXISTS freelancer_amount DOUBLE PRECISION NULL")
    op.execute("ALTER TABLE payments ADD COLUMN IF NOT EXISTS split_status VARCHAR(30) NULL")


def downgrade() -> None:
    op.execute("ALTER TABLE payments DROP COLUMN IF EXISTS split_status")
    op.execute("ALTER TABLE payments DROP COLUMN IF EXISTS freelancer_amount")
    op.execute("ALTER TABLE payments DROP COLUMN IF EXISTS platform_fee")
    op.execute("ALTER TABLE profiles DROP COLUMN IF EXISTS cashfree_vendor_status")
    op.execute("ALTER TABLE profiles DROP COLUMN IF EXISTS cashfree_vendor_id")
    for table in CURRENCY_TABLES:
        op.execute(f"UPDATE {table} SET currency = 'USD' WHERE currency = 'INR'")
