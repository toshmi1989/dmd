"""the context of a referral in an order

Revision ID: 0013
Revises: 0012
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0013'
down_revision = '0012'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('order', sa.Column('context', postgresql.JSONB(astext_type=sa.Text()), nullable=True), schema='orders')


def downgrade() -> None:
    op.drop_column('order', 'context', schema='orders')
