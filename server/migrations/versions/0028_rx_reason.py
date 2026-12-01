"""visits: justification of a prescription (rule, protocol page)

Revision ID: 0028
Revises: 0027
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0028'
down_revision = '0027'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('visit_rx', sa.Column('reason', postgresql.JSONB(astext_type=sa.Text()), nullable=True), schema='visits')


def downgrade() -> None:
    op.drop_column('visit_rx', 'reason', schema='visits')
