"""network: plan of a day-hospital course on the referral

Revision ID: 0027
Revises: 0026
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0027'
down_revision = '0026'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('referral', sa.Column('plan', postgresql.JSONB(astext_type=sa.Text()), nullable=True), schema='network')


def downgrade() -> None:
    op.drop_column('referral', 'plan', schema='network')
