"""visits: клинические формулировки реестра DMED (3,9 млн строк по 12,9 тыс. кодов) и выбранная формулировка диагноза

Revision ID: 0037
Revises: 0036
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0037'
down_revision = '0036'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('visit_dx', sa.Column('clinical', postgresql.JSONB(), nullable=True), schema='visits')
    op.create_table('icd_text', sa.Column('id', sa.Integer(), autoincrement=False, primary_key=True),
                    sa.Column('cyr', sa.String(), nullable=False), sa.Column('uz', sa.String(), nullable=False), schema='visits')
    op.create_table('icd_variant', sa.Column('code', sa.String(length=12), primary_key=True),
                    sa.Column('data', postgresql.JSONB(), nullable=False), schema='visits')
    op.create_table('icd_variant_meta', sa.Column('key', sa.String(length=20), primary_key=True),
                    sa.Column('value', postgresql.JSONB(), nullable=False), schema='visits')


def downgrade() -> None:
    op.drop_table('icd_variant_meta', schema='visits')
    op.drop_table('icd_variant', schema='visits')
    op.drop_table('icd_text', schema='visits')
    op.drop_column('visit_dx', 'clinical', schema='visits')
