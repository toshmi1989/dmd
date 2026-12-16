"""visits: проверка карты перед подписью — что врач подтвердил (код пункта → отпечаток данных, на которых он подтверждён)

Revision ID: 0038
Revises: 0037
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = '0038'
down_revision = '0037'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('visit', sa.Column('review_ok', JSONB(), nullable=True), schema='visits')


def downgrade() -> None:
    op.drop_column('visit', 'review_ok', schema='visits')
