"""first or repeated visit

Revision ID: 0008
Revises: 0007
"""
from alembic import op
import sqlalchemy as sa

revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('visit', sa.Column('kind', sa.String(length=10), nullable=True), schema='visits')


def downgrade() -> None:
    op.drop_column('visit', 'kind', schema='visits')
