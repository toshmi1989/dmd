"""the doctor takes the patient without the nurse

Revision ID: 0009
Revises: 0008
"""
from alembic import op
import sqlalchemy as sa

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('visit', sa.Column('took', sa.Boolean(), server_default='false', nullable=False), schema='visits')


def downgrade() -> None:
    op.drop_column('visit', 'took', schema='visits')
