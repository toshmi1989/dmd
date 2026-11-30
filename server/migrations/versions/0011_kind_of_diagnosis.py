"""kind of a diagnosis: main or concomitant

Revision ID: 0011
Revises: 0010
"""
from alembic import op
import sqlalchemy as sa

revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('visit_dx', sa.Column('kind', sa.String(length=12), server_default='main', nullable=False), schema='visits')


def downgrade() -> None:
    op.drop_column('visit_dx', 'kind', schema='visits')
