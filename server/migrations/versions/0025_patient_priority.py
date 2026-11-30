"""patients: queue priority flags

Revision ID: 0025
Revises: 0024
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0025'
down_revision = '0024'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('patient', sa.Column('priority', postgresql.JSONB(astext_type=sa.Text()), server_default='[]', nullable=False), schema='patients')


def downgrade() -> None:
    op.drop_column('patient', 'priority', schema='patients')
