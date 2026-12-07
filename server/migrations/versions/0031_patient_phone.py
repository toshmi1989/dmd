"""patients: телефон пациента — канал плановых звонков дистанционного скрининга (ТЗ 7.3)

Revision ID: 0031
Revises: 0030
"""
from alembic import op
import sqlalchemy as sa

revision = '0031'
down_revision = '0030'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('patient', sa.Column('phone', sa.String(length=30), nullable=False, server_default=''), schema='patients')


def downgrade() -> None:
    op.drop_column('patient', 'phone', schema='patients')
