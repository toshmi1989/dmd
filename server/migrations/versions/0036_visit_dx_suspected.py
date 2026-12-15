"""visits: диагноз под вопросом («?», подозрение) — по реестру DMED от этого зависит маршрут

Revision ID: 0036
Revises: 0035
"""
from alembic import op
import sqlalchemy as sa

revision = '0036'
down_revision = '0035'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('visit_dx', sa.Column('suspected', sa.Boolean(), nullable=False, server_default=sa.false()), schema='visits')


def downgrade() -> None:
    op.drop_column('visit_dx', 'suspected', schema='visits')
