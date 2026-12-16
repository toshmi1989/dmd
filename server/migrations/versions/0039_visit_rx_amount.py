"""visits: объём на приём для жидких форм (мл или капли) — суспензии, сиропы, капли для детей

Revision ID: 0039
Revises: 0038
"""
from alembic import op
import sqlalchemy as sa

revision = '0039'
down_revision = '0038'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('visit_rx', sa.Column('amount', sa.Float(), nullable=True), schema='visits')


def downgrade() -> None:
    op.drop_column('visit_rx', 'amount', schema='visits')
