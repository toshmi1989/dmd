"""constructor: package marked as a bug fix (allowed during a change freeze)

Revision ID: 0023
Revises: 0022
"""
from alembic import op
import sqlalchemy as sa

revision = '0023'
down_revision = '0022'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('package', sa.Column('fix', sa.Boolean(), server_default='false', nullable=False), schema='registry')


def downgrade() -> None:
    op.drop_column('package', 'fix', schema='registry')
